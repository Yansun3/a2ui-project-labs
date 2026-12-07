"""A2UI v1.0 Macro Transformer Engine and Campaign Studio Macro Catalog.

Implements the A2UI Macros specification (`@macro`, `MacroExpander`,
`transform_to_inference_catalog`, and `transform_to_transport`) alongside
reusable Campaign Studio macros (including Demo Scenario 1's
`TrendExplanationCanvas` for "Lego Dragon Ball Shenron Set" and the 6-tab
`CampaignStudioShell`) for the Gemini Enterprise & Google ADK Marketing
Multi-Agent
system.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
import copy
import dataclasses
import inspect
import types
from typing import Annotated, Any, Literal, TypeAlias, Union, get_args, get_origin

import pydantic

# Maximum nested macro expansion depth before raising RecursionError.
MAX_EXPANSION_DEPTH = 16

A2UI_PROTOCOL_VERSION = "1.0"
COMPOSITE_CATALOG_URL = (
    "https://www.gstatic.com/vertexaisearch/a2ui/v1_0/"
    "gemini_enterprise_composite_catalog.json"
)
COMMON_TYPES_URL = "https://a2ui.org/specification/v1_0/common_types.json"


# ---------------------------------------------------------------------------
# 1. A2UI v1.0 Fluent Component Builder Core & Flattener
# ---------------------------------------------------------------------------
class BuilderBaseModel(pydantic.BaseModel):
  """Base Pydantic model for A2UI v1.0 fluent component builders."""

  model_config = pydantic.ConfigDict(
      extra="forbid",
      arbitrary_types_allowed=False,
      populate_by_name=True,
  )


class DataBinding(BuilderBaseModel):
  """Dynamic reference to a JSON Pointer path in the client data model."""

  path: str = pydantic.Field(
      serialization_alias="@path",
      validation_alias=pydantic.AliasChoices("@path", "path"),
  )


class FunctionCall(BuilderBaseModel):
  """Client-side function invocation in A2UI v1.0."""

  call: str = pydantic.Field(
      serialization_alias="@call",
      validation_alias=pydantic.AliasChoices("@call", "call"),
  )
  args: dict[str, Any] = pydantic.Field(default_factory=dict)
  catalog_id: str | None = pydantic.Field(
      default=None,
      serialization_alias="catalogId",
      validation_alias=pydantic.AliasChoices("catalog_id", "catalogId"),
  )


class ActionEvent(BuilderBaseModel):
  """Server-dispatched action event with optional context dictionary."""

  name: str
  context: dict[str, Any] | None = None
  user_message: str | DataBinding | FunctionCall | None = pydantic.Field(
      default=None,
      serialization_alias="userMessage",
      validation_alias=pydantic.AliasChoices("user_message", "userMessage"),
  )


class Action(BuilderBaseModel):
  """Dispatches either a server `event` or a client `function_call`."""

  event: ActionEvent | None = None
  function_call: FunctionCall | None = pydantic.Field(
      default=None,
      serialization_alias="functionCall",
      validation_alias=pydantic.AliasChoices("function_call", "functionCall"),
  )

  @pydantic.model_validator(mode="after")
  def _validate_branch(self) -> Action:
    if (self.event is None) == (self.function_call is None):
      raise ValueError(
          "Action requires exactly one of 'event' or 'function_call'."
      )
    return self


class AccessibilityAttributes(BuilderBaseModel):
  """Accessibility attributes for A2UI v1.0 components."""

  label: str | DataBinding | FunctionCall | None = None
  description: str | DataBinding | FunctionCall | None = None
  live: Literal["off", "polite", "assertive"] | None = None
  hidden: bool | DataBinding | FunctionCall | None = None


class CheckRule(BuilderBaseModel):
  """Reactive validation check rule."""

  condition: bool | DataBinding | FunctionCall
  message: str | None = None


class IdAllocator:
  """Deterministic allocator generating `<scope_prefix>__<type>_<n>` IDs."""

  def __init__(
      self,
      scope_prefix: str = "c",
      existing_ids: set[str] | None = None,
  ):
    """Initializes the instance."""
    self.scope_prefix = scope_prefix
    self.counters: dict[str, int] = {}
    self.existing_ids: set[str] = set(existing_ids) if existing_ids else set()

  def allocate(
      self, component_name: str, preferred_id: str | None = None
  ) -> str:
    """Allocates a unique, deterministic component ID."""
    if preferred_id:
      candidate = f"{self.scope_prefix}__{preferred_id}"
      self.existing_ids.add(candidate)
      return candidate
    prefix = component_name.lower()
    while True:
      self.counters[prefix] = self.counters.get(prefix, 0) + 1
      candidate = f"{self.scope_prefix}__{prefix}_{self.counters[prefix]}"
      if candidate not in self.existing_ids:
        self.existing_ids.add(candidate)
        return candidate


_FLATTEN_CONTEXT_KEY = "a2ui.flatten"


@dataclasses.dataclass
class FlattenContext:
  """State threaded through Pydantic serialization during two-pass flatten."""

  prefix: str
  allocator: IdAllocator | None = None
  reserved: set[str] = dataclasses.field(default_factory=set)
  components: list[dict[str, Any]] = dataclasses.field(default_factory=list)
  assigned: dict[int, str] = dataclasses.field(default_factory=dict)
  visited: set[int] = dataclasses.field(default_factory=set)

  @property
  def scanning(self) -> bool:
    """True during Pass 1 while reserving author-supplied IDs."""
    return self.allocator is None

  def as_serialization_context(self) -> dict[str, Any]:
    """Wraps this context for Pydantic `model_dump`."""
    return {_FLATTEN_CONTEXT_KEY: self}


class ComponentBuilderNode(BuilderBaseModel):
  """Base class for all A2UI v1.0 component builder nodes."""

  model_config = pydantic.ConfigDict(
      extra="allow",
      validate_assignment=True,
      populate_by_name=True,
  )

  component: str = ""
  id: str | None = None
  catalog_id: str | None = pydantic.Field(
      default=None,
      serialization_alias="@catalogId",
      validation_alias=pydantic.AliasChoices(
          "catalog_id", "@catalogId", "catalogId"
      ),
  )
  accessibility: AccessibilityAttributes | None = pydantic.Field(
      default=None,
      serialization_alias="@accessibility",
      validation_alias=pydantic.AliasChoices("accessibility", "@accessibility"),
  )
  metadata: dict[str, Any] | None = pydantic.Field(
      default=None,
      serialization_alias="@metadata",
      validation_alias=pydantic.AliasChoices("metadata", "@metadata"),
  )

  def flatten(self, prefix: str | None = None) -> list[dict[str, Any]]:
    """Flattens this component subtree into post-order wire dictionaries."""
    return flatten_component_tree(self, root_id=prefix)


class ComponentRef(ComponentBuilderNode):
  """References an external surface component by `id` without re-emitting it."""

  def __init__(self, id: str, **kwargs: Any):  # pylint: disable=redefined-builtin
    """Initializes the instance."""
    super().__init__(id=id, **kwargs)


class MacroCallNode(ComponentBuilderNode):
  """Represents a nested macro invocation inside a builder tree."""

  macro_name: str = ""
  macro_kwargs: dict[str, Any] = pydantic.Field(default_factory=dict)


def _flatten_context_of(
    info: pydantic.SerializationInfo,
) -> FlattenContext | None:
  context = info.context
  if isinstance(context, dict):
    found = context.get(_FLATTEN_CONTEXT_KEY)
    if isinstance(found, FlattenContext):
      return found
  return None


def _dump_component(
    node: ComponentBuilderNode,
    component_id: str,
    context: FlattenContext,
) -> dict[str, Any]:
  """Serializes a `ComponentBuilderNode` to an A2UI wire dictionary."""
  payload = node.model_dump(
      by_alias=True,
      exclude_none=True,
      context=context.as_serialization_context(),
  )
  rest = {
      k: v
      for k, v in payload.items()
      if k not in ("component", "id", "macro_name", "macro_kwargs")
  }
  return {
      "component": payload.get("component", node.component),
      "id": component_id,
      **rest,
  }


def _emit_component(node: ComponentBuilderNode, context: FlattenContext) -> str:
  """Resolves a builder node to its wire ID and emits children first."""
  if isinstance(node, ComponentRef):
    return node.id or ""

  key = id(node)
  if context.scanning:
    if key in context.visited:
      return node.id or ""
    context.visited.add(key)
    if node.id:
      context.reserved.add(node.id)
      context.reserved.add(f"{context.prefix}__{node.id}")
    node.model_dump(
        by_alias=True,
        exclude_none=True,
        context=context.as_serialization_context(),
    )
    return node.id or ""

  assigned = context.assigned.get(key)
  if assigned is not None:
    return assigned

  if context.allocator is None:
    raise RuntimeError("FlattenContext allocator is not initialized.")
  allocated = context.allocator.allocate(node.component, preferred_id=node.id)
  context.assigned[key] = allocated
  context.components.append(_dump_component(node, allocated, context))
  return allocated


def _serialize_child(
    node: ComponentBuilderNode, info: pydantic.SerializationInfo
) -> Any:
  context = _flatten_context_of(info)
  if context is None:
    return node.model_dump(by_alias=True, exclude_none=True)
  return _emit_component(node, context)


Child = Annotated[
    ComponentBuilderNode,
    pydantic.PlainSerializer(_serialize_child, return_type=Any),
]


class DynamicChildList(BuilderBaseModel):
  """Repeats `template` for each element in the data model array at `path`."""

  path: str = pydantic.Field(
      validation_alias=pydantic.AliasChoices(
          "path", "data_model_path", "dataModelPath"
      ),
  )
  template: Child = pydantic.Field(
      serialization_alias="componentId",
      validation_alias=pydantic.AliasChoices("template", "componentId"),
  )


ChildList: TypeAlias = Union[Sequence[Child], DynamicChildList]

# Protocol Type Aliases used in Macro Signatures
DynamicString: TypeAlias = Union[str, DataBinding, FunctionCall]
DynamicNumber: TypeAlias = Union[int, float, DataBinding, FunctionCall]
DynamicBoolean: TypeAlias = Union[bool, DataBinding, FunctionCall]
DynamicStringList: TypeAlias = Union[Sequence[str], DataBinding, FunctionCall]
DynamicValue: TypeAlias = Union[
    str,
    int,
    float,
    bool,
    Sequence[Any],
    Mapping[str, Any],
    DataBinding,
    FunctionCall,
]


def flatten_component_tree(
    root: ComponentBuilderNode | Sequence[ComponentBuilderNode],
    root_id: str | None = None,
) -> list[dict[str, Any]]:
  """Flattens a builder subtree into post-order A2UI component dicts."""
  if isinstance(root, Sequence) and not isinstance(
      root, (str, bytes, ComponentBuilderNode)
  ):
    components: list[dict[str, Any]] = []
    for index, item in enumerate(root):
      item_root_id = f"{root_id}_{index}" if root_id else None
      components.extend(flatten_component_tree(item, root_id=item_root_id))
    return components

  if isinstance(root, ComponentRef):
    return []

  prefix = root_id or root.id or "root"

  scan = FlattenContext(prefix=prefix)
  _emit_component(root, scan)
  reserved = scan.reserved
  if root_id:
    reserved.add(root_id)

  allocator = IdAllocator(scope_prefix=prefix, existing_ids=reserved)
  context = FlattenContext(
      prefix=prefix,
      allocator=allocator,
      reserved=reserved,
  )
  resolved_root_id = root_id or root.id or allocator.allocate(root.component)
  context.assigned[id(root)] = resolved_root_id

  payload = _dump_component(root, resolved_root_id, context)
  context.components.append(payload)
  return context.components


# ---------------------------------------------------------------------------
# 2. A2UI v1.0 Basic & Gemini Enterprise Composite Component Builders
# ---------------------------------------------------------------------------
class Text(ComponentBuilderNode):
  """Basic Catalog Text component."""

  component: Literal["Text"] = "Text"
  text: DynamicString
  variant: Literal["caption", "body"] | None = "body"


class Row(ComponentBuilderNode):
  """Basic Catalog Row component."""

  component: Literal["Row"] = "Row"
  children: ChildList
  justify: str | None = "start"
  align: str | None = "stretch"


class Column(ComponentBuilderNode):
  """Basic Catalog Column component."""

  component: Literal["Column"] = "Column"
  children: ChildList
  justify: str | None = "start"
  align: str | None = "stretch"


class Card(ComponentBuilderNode):
  """Basic Catalog Card component."""

  component: Literal["Card"] = "Card"
  child: Child


class Button(ComponentBuilderNode):
  """Basic Catalog Button component."""

  component: Literal["Button"] = "Button"
  child: Child
  variant: str | None = "default"
  action: Action


class Canvas(ComponentBuilderNode):
  """Surface-root Canvas side-panel component."""

  component: Literal["Canvas"] = "Canvas"
  children: ChildList
  card_title: DynamicString | None = pydantic.Field(
      default=None, serialization_alias="cardTitle"
  )
  card_description: DynamicString | None = pydantic.Field(
      default=None, serialization_alias="cardDescription"
  )
  card_icon: DynamicString | None = pydantic.Field(
      default=None, serialization_alias="cardIcon"
  )
  auto_open: DynamicBoolean | None = pydantic.Field(
      default=True, serialization_alias="autoOpen"
  )


class MaterialColumn(ComponentBuilderNode):
  """Vertical Material container component."""

  component: Literal["MaterialColumn"] = "MaterialColumn"
  children: ChildList
  justify: str | None = None
  align: str | None = None
  style: dict[str, Any] | None = None


class MaterialRow(ComponentBuilderNode):
  """Horizontal Material container component."""

  component: Literal["MaterialRow"] = "MaterialRow"
  children: ChildList
  justify: str | None = None
  align: str | None = None
  style: dict[str, Any] | None = None


class MaterialCard(ComponentBuilderNode):
  """Material topic card container component."""

  component: Literal["MaterialCard"] = "MaterialCard"
  children: ChildList
  appearance: Literal["outlined", "raised"] | None = "outlined"
  align: str | None = None
  style: dict[str, Any] | None = None


class MaterialText(ComponentBuilderNode):
  """Material text component with typography usageHint."""

  component: Literal["MaterialText"] = "MaterialText"
  text: DynamicString
  usage_hint: str | None = pydantic.Field(
      default="body1", serialization_alias="usageHint"
  )
  style: dict[str, Any] | None = None


class MaterialIcon(ComponentBuilderNode):
  """Material Symbols icon component."""

  component: Literal["MaterialIcon"] = "MaterialIcon"
  icon: DynamicString
  color: DynamicString | None = None
  style: dict[str, Any] | None = None


class MaterialButton(ComponentBuilderNode):
  """Material action button component."""

  component: Literal["MaterialButton"] = "MaterialButton"
  label: DynamicString | None = None
  leading_icon: DynamicString | None = pydantic.Field(
      default=None, serialization_alias="leadingIcon"
  )
  trailing_icon: DynamicString | None = pydantic.Field(
      default=None, serialization_alias="trailingIcon"
  )
  color: DynamicString | None = None
  variant: DynamicString | None = None
  action: Action | None = None
  style: dict[str, Any] | None = None


class MaterialIconButton(ComponentBuilderNode):
  """Compact Material icon-only action button."""

  component: Literal["MaterialIconButton"] = "MaterialIconButton"
  icon: DynamicString
  action: Action
  aria_label: DynamicString | None = pydantic.Field(
      default=None, serialization_alias="ariaLabel"
  )
  color: DynamicString | None = None


class MaterialImage(ComponentBuilderNode):
  """Material image component."""

  component: Literal["MaterialImage"] = "MaterialImage"
  url: DynamicString
  alt: DynamicString | None = None
  fit: Literal["fill", "contain", "cover", "scaleDown", "none"] | None = "cover"
  width: DynamicString | None = None
  height: DynamicString | None = None
  rounded_corners: DynamicBoolean | None = pydantic.Field(
      default=None, serialization_alias="roundedCorners"
  )
  border_radius: DynamicString | None = pydantic.Field(
      default=None, serialization_alias="borderRadius"
  )


class MaterialSelectOption(BuilderBaseModel):
  """Single option item for `MaterialSelect` or `MaterialChips`."""

  label: DynamicString
  value: str


class MaterialSelect(ComponentBuilderNode):
  """Material dropdown select component."""

  component: Literal["MaterialSelect"] = "MaterialSelect"
  label: DynamicString | None = None
  value: DynamicString | None = None
  options: Sequence[MaterialSelectOption] | DataBinding
  placeholder: DynamicString | None = None


class MaterialChips(ComponentBuilderNode):
  """Material chips selection component."""

  component: Literal["MaterialChips"] = "MaterialChips"
  value: DynamicString | None = None
  options: Sequence[MaterialSelectOption] | DataBinding
  action: Action | None = None


class MaterialTabItem(BuilderBaseModel):
  """Single tab entry in `MaterialTabs` with a child `content` slot."""

  label: str
  content: Child


class MaterialTabs(ComponentBuilderNode):
  """Material tabs container component."""

  component: Literal["MaterialTabs"] = "MaterialTabs"
  tabs: Sequence[MaterialTabItem]
  active_tab: DynamicNumber | None = pydantic.Field(
      default=None, serialization_alias="activeTab"
  )


class MaterialGridList(ComponentBuilderNode):
  """Material grid layout container component."""

  component: Literal["MaterialGridList"] = "MaterialGridList"
  children: ChildList
  cols: DynamicNumber | None = 3
  row_height: DynamicString | None = pydantic.Field(
      default="16:11", serialization_alias="rowHeight"
  )
  gutter_size: DynamicString | None = pydantic.Field(
      default="16px", serialization_alias="gutterSize"
  )


class MaterialTableColumn(BuilderBaseModel):
  """Column definition for `MaterialTable`."""

  header: str
  field: str


class MaterialTable(ComponentBuilderNode):
  """Material structured table component."""

  component: Literal["MaterialTable"] = "MaterialTable"
  columns: Sequence[MaterialTableColumn]
  rows: Sequence[Mapping[str, str]] | DataBinding
  caption: DynamicString | None = None


class MaterialDivider(ComponentBuilderNode):
  """Material horizontal/vertical divider line."""

  component: Literal["MaterialDivider"] = "MaterialDivider"
  inset: DynamicBoolean | None = None
  vertical: DynamicBoolean | None = None


class VegaChart(ComponentBuilderNode):
  """Vega-Lite chart component from the Gemini Enterprise composite catalog."""

  component: Literal["VegaChart"] = "VegaChart"
  spec: DynamicValue
  height: DynamicNumber | None = None


# ---------------------------------------------------------------------------
# 3. A2UI Macro Decorator (`@macro`) & Schema Synthesizer
# ---------------------------------------------------------------------------
@dataclasses.dataclass
class MacroParameterSpec:
  """Metadata and JSON Schema for a single `@macro` function parameter."""

  name: str
  annotation: Any
  required: bool
  default: Any = inspect.Parameter.empty
  description: str = ""
  json_schema: dict[str, Any] = dataclasses.field(default_factory=dict)


@dataclasses.dataclass
class MacroSpec:
  """Registered macro metadata attached to a `@macro`-decorated callable."""

  name: str
  description: str
  func: Callable[..., ComponentBuilderNode]
  parameters: dict[str, MacroParameterSpec]
  schema: dict[str, Any]


def _annotation_to_json_schema(annotation: Any) -> dict[str, Any]:
  """Synthesizes an A2UI v1.0 JSON Schema fragment from a Python annotation."""
  if annotation is inspect.Parameter.empty or annotation is Any:
    return {
        "$ref": f"{COMMON_TYPES_URL}#/$defs/DynamicValue",
    }

  origin = get_origin(annotation)
  args = get_args(annotation)
  if origin is Union:
    non_none = [a for a in args if a is not types.NoneType]
    if len(non_none) == 1 and len(non_none) < len(args):
      return _annotation_to_json_schema(non_none[0])

  if annotation is Child or annotation is ComponentBuilderNode:
    return {"$ref": f"{COMMON_TYPES_URL}#/$defs/ComponentId"}
  if annotation is ChildList:
    return {"$ref": f"{COMMON_TYPES_URL}#/$defs/ChildList"}
  if annotation is Action:
    return {"$ref": f"{COMMON_TYPES_URL}#/$defs/Action"}
  if annotation is AccessibilityAttributes:
    return {"$ref": f"{COMMON_TYPES_URL}#/$defs/AccessibilityAttributes"}
  if annotation == DynamicString:
    return {"$ref": f"{COMMON_TYPES_URL}#/$defs/DynamicString"}
  if annotation == DynamicNumber:
    return {"$ref": f"{COMMON_TYPES_URL}#/$defs/DynamicNumber"}
  if annotation == DynamicBoolean:
    return {"$ref": f"{COMMON_TYPES_URL}#/$defs/DynamicBoolean"}
  if annotation == DynamicStringList:
    return {"$ref": f"{COMMON_TYPES_URL}#/$defs/DynamicStringList"}
  if annotation == DynamicValue:
    return {"$ref": f"{COMMON_TYPES_URL}#/$defs/DynamicValue"}

  if origin is Literal:
    return {"type": "string", "enum": list(args)}

  if annotation is str:
    return {"type": "string"}
  if annotation is int:
    return {"type": "integer"}
  if annotation is float:
    return {"type": "number"}
  if annotation is bool:
    return {"type": "boolean"}

  if origin in (list, Sequence):
    inner = args[0] if args else Any
    if inner is CheckRule:
      return {
          "type": "array",
          "items": {"$ref": f"{COMMON_TYPES_URL}#/$defs/CheckRule"},
      }
    if inner is Child or inner is ComponentBuilderNode:
      return {"$ref": f"{COMMON_TYPES_URL}#/$defs/ChildList"}
    return {"type": "array", "items": _annotation_to_json_schema(inner)}

  if origin in (dict, Mapping):
    return {"type": "object"}

  return {"type": "string"}


def _parse_docstring_args(docstring: str | None) -> tuple[str, dict[str, str]]:
  """Extracts summary description and `Args:` parameter descriptions."""
  if not docstring:
    return "", {}
  lines = [line.strip() for line in docstring.strip().splitlines()]
  summary_lines: list[str] = []
  arg_descriptions: dict[str, str] = {}
  in_args = False
  current_arg: str | None = None

  for line in lines:
    if line in ("Args:", "Arguments:", "Parameters:"):
      in_args = True
      continue
    if line in ("Returns:", "Raises:", "Yields:"):
      in_args = False
      current_arg = None
      continue
    if not in_args:
      if line:
        summary_lines.append(line)
    else:
      if ":" in line:
        candidate, desc = line.split(":", 1)
        candidate = candidate.strip()
        if candidate.isidentifier():
          current_arg = candidate
          arg_descriptions[current_arg] = desc.strip()
          continue
      if current_arg and line:
        arg_descriptions[current_arg] = (
            f"{arg_descriptions[current_arg]} {line}".strip()
        )

  summary = " ".join(summary_lines)
  return summary, arg_descriptions


def _build_macro_spec(
    func: Callable[..., ComponentBuilderNode],
    name: str | None = None,
    description: str | None = None,
) -> MacroSpec:
  """Builds a `MacroSpec` from a macro function's signature and docstring."""
  macro_name = name or func.__name__
  doc_summary, arg_docs = _parse_docstring_args(inspect.getdoc(func))
  macro_desc = description or doc_summary or f"A2UI Macro {macro_name}."

  sig = inspect.signature(func)
  type_hints = inspect.get_annotations(func, eval_str=True)

  param_specs: dict[str, MacroParameterSpec] = {}
  properties: dict[str, Any] = {
      "component": {"const": macro_name},
      "id": {"type": "string", "description": "Unique component instance ID."},
  }
  required_fields: list[str] = ["component", "id"]

  for param_name, param in sig.parameters.items():
    if param.kind in (
        inspect.Parameter.VAR_POSITIONAL,
        inspect.Parameter.VAR_KEYWORD,
    ):
      continue
    annotation = type_hints.get(param_name, param.annotation)
    is_required = param.default is inspect.Parameter.empty
    prop_schema = _annotation_to_json_schema(annotation)
    param_desc = arg_docs.get(param_name, "")
    if param_desc:
      prop_schema = {**prop_schema, "description": param_desc}
    if not is_required and param.default is not None:
      if isinstance(param.default, (str, int, float, bool)):
        prop_schema = {**prop_schema, "default": param.default}

    properties[param_name] = prop_schema
    if is_required:
      required_fields.append(param_name)

    param_specs[param_name] = MacroParameterSpec(
        name=param_name,
        annotation=annotation,
        required=is_required,
        default=param.default,
        description=param_desc,
        json_schema=prop_schema,
    )

  schema = {
      "type": "object",
      "description": macro_desc,
      "properties": properties,
      "required": required_fields,
      "additionalProperties": False,
  }
  return MacroSpec(
      name=macro_name,
      description=macro_desc,
      func=func,
      parameters=param_specs,
      schema=schema,
  )


def macro(
    func: Callable[..., ComponentBuilderNode] | None = None,
    *,
    name: str | None = None,
    description: str | None = None,
) -> Any:
  """Decorator registering a Python builder function as an A2UI Macro.

  Can be used bare (`@macro`) or with keyword arguments
  (`@macro(name="CustomName", description="...")`).

  Args:
    func: The macro function returning a `ComponentBuilderNode`, or `None` when
      invoked with keyword arguments.
    name: Optional explicit macro component name for the LLM catalog.
    description: Optional description overriding the function docstring.

  Returns:
    The decorated function with `__a2ui_macro__` metadata attached.
  """

  def _decorator(
      target_fn: Callable[..., ComponentBuilderNode],
  ) -> Callable[..., ComponentBuilderNode]:
    spec = _build_macro_spec(target_fn, name=name, description=description)
    setattr(target_fn, "__a2ui_macro__", spec)
    return target_fn

  if func is not None:
    return _decorator(func)
  return _decorator


# ---------------------------------------------------------------------------
# 4. MacroExpander Runtime (Schema Injection + Wire Lowering)
# ---------------------------------------------------------------------------
def _coerce_arg(value: Any, annotation: Any) -> Any:
  """Coerces raw JSON arguments from the LLM into typed builder objects."""
  if value is None:
    return None

  origin = get_origin(annotation)
  args = get_args(annotation)
  if origin is Union:
    non_none = [a for a in args if a is not types.NoneType]
    if len(non_none) == 1:
      annotation = non_none[0]
      origin = get_origin(annotation)
      args = get_args(annotation)

  if annotation is Child or annotation is ComponentBuilderNode:
    if isinstance(value, str):
      return ComponentRef(id=value)
    if isinstance(value, ComponentBuilderNode):
      return value

  if annotation is ChildList or (
      origin in (list, Sequence)
      and args
      and (args[0] is Child or args[0] is ComponentBuilderNode)
  ):
    if isinstance(value, list):
      return [
          ComponentRef(id=item) if isinstance(item, str) else item
          for item in value
      ]
    if isinstance(value, dict) and (
        "path" in value or "dataModelPath" in value
    ):
      tmpl = value.get("componentId") or value.get("template") or ""
      path_val = value.get("path") or value.get("dataModelPath") or ""
      return DynamicChildList(
          path=path_val,
          template=(ComponentRef(id=tmpl) if isinstance(tmpl, str) else tmpl),
      )

  if annotation is Action:
    if isinstance(value, str):
      return Action(event=ActionEvent(name=value))
    if isinstance(value, dict):
      return Action.model_validate(value)
    if isinstance(value, Action):
      return value

  if isinstance(value, dict):
    if set(value.keys()) in ({"@path"}, {"path"}):
      path_val = value.get("@path", value.get("path"))
      if isinstance(path_val, str):
        return DataBinding(path=path_val)
    if ("@call" in value and isinstance(value.get("@call"), str)) or (
        "call" in value and isinstance(value.get("call"), str)
    ):
      return FunctionCall.model_validate(value)

  return value


class MacroExpander:
  """Transforms A2UI catalogs for LLM inference and expands macros to wire JSON."""

  def __init__(
      self,
      macros: Sequence[Callable[..., ComponentBuilderNode]] | None = None,
      catalog: Mapping[str, Any] | None = None,
  ):
    """Initializes the instance.

    Args:
      macros: Sequence of `@macro`-decorated functions, or `None` for an empty
        registry.
      catalog: Optional base A2UI v1.0 JSON Schema catalog dictionary, or `None`
        to start with an empty component catalog.
    """
    self._macros: dict[str, MacroSpec] = {}
    self._catalog: dict[str, Any] = copy.deepcopy(dict(catalog or {}))
    for fn in macros or []:
      self.register(fn)

  @property
  def macro_names(self) -> list[str]:
    """The names of all registered macros."""
    return list(self._macros.keys())

  def register(self, func: Callable[..., ComponentBuilderNode]) -> MacroSpec:
    """Registers a `@macro`-decorated function (or wraps a plain function)."""
    spec = getattr(func, "__a2ui_macro__", None)
    if spec is None:
      spec = _build_macro_spec(func)
      setattr(func, "__a2ui_macro__", spec)
    self._macros[spec.name] = spec
    return spec

  def transform_to_inference_catalog(
      self,
      passthrough_components: Sequence[str] | None = None,
  ) -> dict[str, Any]:
    """Injects macro JSON schemas into the base catalog for LLM inference.

    Args:
      passthrough_components: Optional allowlist of primitive component names to
        retain in the catalog alongside the registered macros. When `None`, all
        base catalog components are preserved. When `[]`, only macros are
        exposed to the LLM.

    Returns:
      A new catalog dictionary containing the macro component definitions.
    """
    result = copy.deepcopy(self._catalog)
    result.setdefault("protocolVersion", A2UI_PROTOCOL_VERSION)
    base_components = dict(result.get("components", {}))
    if passthrough_components is not None:
      allowed = set(passthrough_components)
      filtered_components = {
          k: v for k, v in base_components.items() if k in allowed
      }
    else:
      filtered_components = base_components

    for macro_name, spec in self._macros.items():
      filtered_components[macro_name] = copy.deepcopy(spec.schema)

    result["components"] = filtered_components
    return result

  def _expand_node_tree(
      self,
      node: ComponentBuilderNode,
      depth: int,
  ) -> ComponentBuilderNode:
    """Recursively expands nested macros inside a `ComponentBuilderNode` tree."""
    if depth > MAX_EXPANSION_DEPTH:
      raise RecursionError(
          f"Macro expansion exceeded maximum depth of {MAX_EXPANSION_DEPTH}"
      )

    if isinstance(node, ComponentRef):
      return node

    if isinstance(node, MacroCallNode) or node.component in self._macros:
      macro_name = (
          node.macro_name
          if isinstance(node, MacroCallNode) and node.macro_name
          else node.component
      )
      spec = self._macros[macro_name]
      if isinstance(node, MacroCallNode):
        raw_kwargs = dict(node.macro_kwargs)
      else:
        raw_kwargs = {
            k: v
            for k, v in node.model_dump(exclude_none=True).items()
            if k not in ("component", "id")
        }
      coerced_kwargs = {}
      for k, v in raw_kwargs.items():
        if k in spec.parameters:
          coerced_kwargs[k] = _coerce_arg(v, spec.parameters[k].annotation)
        else:
          coerced_kwargs[k] = v
      expanded_root = spec.func(**coerced_kwargs)
      if node.id and not expanded_root.id:
        expanded_root.id = node.id
      return self._expand_node_tree(expanded_root, depth + 1)

    for field_name in type(node).model_fields:
      val = getattr(node, field_name, None)
      if isinstance(val, ComponentBuilderNode):
        setattr(node, field_name, self._expand_node_tree(val, depth))
      elif isinstance(val, list):
        new_list = []
        for item in val:
          if isinstance(item, ComponentBuilderNode):
            new_list.append(self._expand_node_tree(item, depth))
          elif isinstance(item, MaterialTabItem):
            item.content = self._expand_node_tree(item.content, depth)
            new_list.append(item)
          else:
            new_list.append(item)
        setattr(node, field_name, new_list)
      elif isinstance(val, DynamicChildList):
        val.template = self._expand_node_tree(val.template, depth)

    return node

  def expand_component_dict(
      self,
      component_dict: Mapping[str, Any],
      depth: int = 0,
  ) -> list[dict[str, Any]]:
    """Expands a single component dict if it is a registered macro."""
    if depth > MAX_EXPANSION_DEPTH:
      raise RecursionError(
          f"Macro expansion exceeded maximum depth of {MAX_EXPANSION_DEPTH}"
      )

    comp_type = component_dict.get("component")
    if not isinstance(comp_type, str) or comp_type not in self._macros:
      return [dict(component_dict)]

    spec = self._macros[comp_type]
    instance_id = component_dict.get("id") or "root"

    call_kwargs: dict[str, Any] = {}
    for param_name, param_spec in spec.parameters.items():
      if param_name in component_dict:
        call_kwargs[param_name] = _coerce_arg(
            component_dict[param_name], param_spec.annotation
        )

    builder_tree = spec.func(**call_kwargs)
    expanded_tree = self._expand_node_tree(builder_tree, depth + 1)
    flattened = flatten_component_tree(expanded_tree, root_id=instance_id)

    final_components: list[dict[str, Any]] = []
    for item in flattened:
      if item.get("component") in self._macros:
        final_components.extend(self.expand_component_dict(item, depth + 1))
      else:
        final_components.append(item)
    return final_components

  def transform_to_transport(self, payload: Any) -> Any:
    """Lowers all macro invocations in an A2UI payload into standard primitives.

    Args:
      payload: Parsed JSON A2UI payload or component dictionary.

    Returns:
      The lowered A2UI transport payload containing only primitive catalog
      components.
    """
    if isinstance(payload, list):
      return [self.transform_to_transport(item) for item in payload]

    if not isinstance(payload, Mapping):
      return payload

    for block_key in ("createSurface", "updateComponents"):
      if block_key in payload and isinstance(payload[block_key], Mapping):
        envelope = copy.deepcopy(dict(payload))
        block = dict(envelope[block_key])
        raw_components = block.get("components")
        if isinstance(raw_components, list):
          expanded_list: list[dict[str, Any]] = []
          for comp in raw_components:
            if isinstance(comp, Mapping):
              expanded_list.extend(self.expand_component_dict(comp))
            else:
              expanded_list.append(comp)
          block["components"] = expanded_list
        envelope[block_key] = block
        return envelope

    if "component" in payload:
      return self.expand_component_dict(payload)

    return dict(payload)

  def transform_to_inference(self, payload: Any) -> Any:
    """Symmetry hook for transport-to-inference transformation."""
    return copy.deepcopy(payload)


# ---------------------------------------------------------------------------
# 5. Campaign Studio Macro Library (Demo Scenario 1 & Full 6-Tab Workspace)
# ---------------------------------------------------------------------------
@macro
def TrendInsightCard(  # pylint: disable=invalid-name
    title: DynamicString,
    category: DynamicString,
    growth_badge: DynamicString,
    summary: DynamicString,
    action_event: Action = Action(
        event=ActionEvent(name="exploreTrendInStudio")
    ),
) -> ComponentBuilderNode:
  """Reusable Campaign Studio trend card with growth badge and studio action.

  Args:
    title: Trend headline (e.g., 'Lego Dragon Ball Shenron Set').
    category: Trend pillar ('Launch', 'Culture Trend', or 'News Signal').
    growth_badge: Search interest growth badge (e.g., '+520% Breakout').
    summary: Concise marketing intelligence summary for the trend.
    action_event: Action triggered when clicking 'Explore Trend'.

  Returns:
    A `MaterialCard` component tree representing the trend insight card.
  """
  if isinstance(action_event, str):
    action_event = Action(event=ActionEvent(name=action_event))
  return MaterialCard(
      appearance="outlined",
      children=[
          MaterialColumn(
              children=[
                  MaterialRow(
                      justify="spaceBetween",
                      align="center",
                      children=[
                          MaterialText(text=category, usage_hint="caption"),
                          MaterialText(
                              text=growth_badge, usage_hint="subtitle2"
                          ),
                      ],
                  ),
                  MaterialText(text=title, usage_hint="h4"),
                  MaterialText(text=summary, usage_hint="body2"),
                  MaterialButton(
                      label="Activate in Brief",
                      leading_icon="auto_awesome",
                      variant="stroked",
                      color="primary",
                      action=action_event,
                  ),
              ],
          )
      ],
  )


@macro
def TrendExplanationCanvas(  # pylint: disable=invalid-name
    trend_name: DynamicString = "Lego Dragon Ball Shenron Set",
    summary: DynamicString = (
        "The LEGO Icons Dragon Ball: Shenron & Goku set (11390) marks the"
        " official debut collaboration between the LEGO Group and Toei"
        " Animation, bringing Akira Toriyama's legendary anime universe to life"
        " in brick form. Comprising 1,764 pieces, the display model depicts the"
        " Eternal Dragon Shenron in a dramatic coiled pose rising above all"
        " seven Dragon Balls alongside a Kid Goku minifigure riding his Flying"
        " Nimbus cloud."
    ),
    key_identifiers: DynamicString = (
        "The trend is centered around hashtags such as #LEGODragonBall,"
        " #Shenron, #LEGO11390, and #Goku, along with official reveal teasers,"
        " unboxing videos, and side-by-side comparison posts against other"
        " LEGO dragons."
    ),
    user_participation: DynamicString = (
        "Adult fans of LEGO (AFOLs), anime influencers, and toy reviewers are"
        " posting detailed first-look impressions, unboxing videos, and build"
        " reviews on YouTube, TikTok, and Reddit. Enthusiasts frequently"
        " analyze the intricate scaling of the 1,764-piece dragon structure,"
        " highlight the printed 2x8 Dragon Ball logo plaque, and showcase"
        " custom display poses for the detachable Kid Goku minifigure."
    ),
    audience_profile: DynamicString = (
        "The target audience is primarily adult anime fans and adult LEGO"
        " collectors (18+) who grew up with original Dragon Ball and Dragon"
        " Ball Z media. It also attracts casual builders and pop culture"
        " enthusiasts who collect display-focused memorabilia for desks or home"
        " display shelves."
    ),
    timeline: DynamicString = (
        "Teased in late September 2026 and officially revealed on September 29,"
        " 2026, the set became available via LEGO Insiders early access on"
        " November 1, 2026, with global general release on November 4, 2026."
        " The initial launch marks the start of a multi-year partnership with"
        " additional Dragon Ball sets planned for 2027."
    ),
    vega_spec: DynamicValue = DataBinding(path="/engagement/vega_spec"),
) -> ComponentBuilderNode:
  """Demo Scenario 1 split-view Trend Explanation Canvas (`About` & `Engagement`).

  Renders the complete Campaign Studio Trend Explanation Canvas matching Demo
  Scenario 1 ("Lego Dragon Ball Shenron Set"), including the header bar with
  Save button, About tab (top YouTube video cards, Summary, Key identifiers,
  User participation, Audience profile, Timeline, and expandable Sources), and
  Engagement tab (30-day Trend engagement over time VegaChart plus Social media
  posts with All/YouTube/TikTok filter pills and 40 ranked thumbnails).

  Args:
    trend_name: Display name of the researched trend.
    summary: Executive summary of the trend discovery.
    key_identifiers: Main hashtags, reveals, and visual identifiers.
    user_participation: Breakdown of how creators and fans participate.
    audience_profile: Target demographic and psychographic profile.
    timeline: Origin, reveal, and release timeline milestones.
    vega_spec: Vega-Lite specification or DataBinding for 30-day engagement.

  Returns:
    A `Canvas` root component tree containing the About and Engagement tabs.
  """
  header_bar = MaterialRow(
      justify="spaceBetween",
      align="center",
      style={"border": "1px solid #e5e7eb", "padding": "14px 24px"},
      children=[
          MaterialRow(
              align="center",
              children=[
                  MaterialIcon(icon="query_stats", color="primary"),
                  MaterialText(text=trend_name, usage_hint="h3"),
              ],
          ),
          MaterialRow(
              align="center",
              children=[
                  MaterialButton(
                      label="Save",
                      leading_icon="bookmark_add",
                      variant="raised",
                      color="primary",
                      action=Action(
                          event=ActionEvent(
                              name="saveTrendToSources",
                              context={"trend_name": str(trend_name)},
                          )
                      ),
                  ),
                  MaterialIconButton(
                      icon="close",
                      aria_label="Close Trend Canvas",
                      action=Action(event=ActionEvent(name="closeTrendCanvas")),
                  ),
              ],
          ),
      ],
  )

  top_youtube_template = MaterialCard(
      appearance="outlined",
      children=[
          MaterialColumn(
              children=[
                  MaterialImage(
                      url=DataBinding(path="thumbnail_url"),
                      alt=DataBinding(path="title"),
                      fit="cover",
                      rounded_corners=True,
                  ),
                  MaterialRow(
                      justify="spaceBetween",
                      align="center",
                      children=[
                          MaterialColumn(
                              children=[
                                  MaterialText(
                                      text=DataBinding(path="channel"),
                                      usage_hint="caption",
                                  ),
                                  MaterialText(
                                      text=DataBinding(path="title"),
                                      usage_hint="subtitle2",
                                  ),
                                  MaterialText(
                                      text=DataBinding(path="views"),
                                      usage_hint="caption",
                                  ),
                              ]
                          ),
                          MaterialIconButton(
                              icon="play_circle",
                              aria_label="Watch on YouTube",
                              action=Action(
                                  event=ActionEvent(
                                      name="playVideo",
                                      context={"source": "youtube"},
                                  )
                              ),
                          ),
                      ],
                  ),
              ]
          )
      ],
  )

  top_youtube_grid = MaterialGridList(
      cols=2,
      gutter_size="16px",
      row_height="16:10",
      children=DynamicChildList(
          path="/about/top_youtube_videos",
          template=top_youtube_template,
      ),
  )

  summary_card = MaterialCard(
      appearance="outlined",
      children=[
          MaterialColumn(
              children=[
                  MaterialText(text=summary, usage_hint="body1"),
                  MaterialRow(
                      justify="end",
                      children=[
                          MaterialText(text="Lego +1", usage_hint="caption"),
                      ],
                  ),
              ]
          )
      ],
  )

  artifacts_card = MaterialCard(
      appearance="outlined",
      children=[
          MaterialColumn(
              children=[
                  MaterialText(text="Key identifiers", usage_hint="h4"),
                  MaterialText(text=key_identifiers, usage_hint="body1"),
                  MaterialText(text="Youtube +1", usage_hint="caption"),
                  MaterialDivider(),
                  MaterialText(text="User participation", usage_hint="h4"),
                  MaterialText(text=user_participation, usage_hint="body1"),
                  MaterialText(text="Forbes +1", usage_hint="caption"),
                  MaterialDivider(),
                  MaterialText(text="Audience profile", usage_hint="h4"),
                  MaterialText(text=audience_profile, usage_hint="body1"),
                  MaterialText(text="Hypebeast", usage_hint="caption"),
                  MaterialDivider(),
                  MaterialText(text="Timeline", usage_hint="h4"),
                  MaterialText(text=timeline, usage_hint="body1"),
                  MaterialText(text="Lego +1", usage_hint="caption"),
              ]
          )
      ],
  )

  sources_card = MaterialCard(
      appearance="outlined",
      children=[
          MaterialColumn(
              children=[
                  MaterialText(text="Sources", usage_hint="h4"),
                  MaterialTable(
                      columns=[
                          MaterialTableColumn(
                              header="Publisher", field="publisher"
                          ),
                          MaterialTableColumn(
                              header="Source Title & Excerpt", field="title"
                          ),
                          MaterialTableColumn(header="URL", field="url"),
                      ],
                      rows=DataBinding(path="/about/sources"),
                  ),
              ]
          )
      ],
  )

  about_tab_content = MaterialColumn(
      children=[
          top_youtube_grid,
          summary_card,
          artifacts_card,
          sources_card,
      ]
  )

  engagement_chart_card = MaterialCard(
      appearance="outlined",
      children=[
          MaterialColumn(
              children=[
                  MaterialRow(
                      justify="spaceBetween",
                      align="center",
                      children=[
                          MaterialColumn(
                              children=[
                                  MaterialText(
                                      text="Trend engagement over time",
                                      usage_hint="h4",
                                  ),
                                  MaterialText(
                                      text="Last 30 days",
                                      usage_hint="caption",
                                  ),
                              ]
                          ),
                          MaterialText(
                              text="Volume · Processing",
                              usage_hint="caption",
                          ),
                      ],
                  ),
                  VegaChart(spec=vega_spec, height=280),
              ]
          )
      ],
  )

  social_post_card_template = MaterialCard(
      appearance="outlined",
      children=[
          MaterialColumn(
              children=[
                  MaterialRow(
                      justify="spaceBetween",
                      align="center",
                      children=[
                          MaterialText(
                              text=DataBinding(path="creator"),
                              usage_hint="caption",
                          ),
                          MaterialText(
                              text=DataBinding(path="age"),
                              usage_hint="caption",
                          ),
                      ],
                  ),
                  MaterialImage(
                      url=DataBinding(path="thumbnail_url"),
                      alt=DataBinding(path="caption"),
                      fit="cover",
                      rounded_corners=True,
                  ),
                  MaterialText(
                      text=DataBinding(path="caption"),
                      usage_hint="body2",
                  ),
                  MaterialRow(
                      justify="spaceBetween",
                      align="center",
                      children=[
                          MaterialText(
                              text=DataBinding(path="views"),
                              usage_hint="subtitle2",
                          ),
                          MaterialIconButton(
                              icon="forum",
                              aria_label="Comment analysis",
                              action=Action(
                                  event=ActionEvent(
                                      name="openCommentAnalysis",
                                      context={"post": "social_post"},
                                  )
                              ),
                          ),
                      ],
                  ),
              ]
          )
      ],
  )

  social_posts_card = MaterialCard(
      appearance="outlined",
      children=[
          MaterialColumn(
              children=[
                  MaterialText(text="Social media posts", usage_hint="h4"),
                  MaterialChips(
                      value=DataBinding(path="/engagement/selected_platform"),
                      options=[
                          MaterialSelectOption(label="All", value="all"),
                          MaterialSelectOption(
                              label="YouTube", value="youtube"
                          ),
                          MaterialSelectOption(label="TikTok", value="tiktok"),
                      ],
                      action=Action(
                          event=ActionEvent(name="selectPlatformFilter")
                      ),
                  ),
                  MaterialGridList(
                      cols=3,
                      gutter_size="14px",
                      row_height="16:12",
                      children=DynamicChildList(
                          path="/engagement/social_posts",
                          template=social_post_card_template,
                      ),
                  ),
              ]
          )
      ],
  )

  engagement_tab_content = MaterialColumn(
      children=[
          engagement_chart_card,
          social_posts_card,
      ]
  )

  tabs = MaterialTabs(
      active_tab=DataBinding(path="/active_tab_index"),
      tabs=[
          MaterialTabItem(label="About", content=about_tab_content),
          MaterialTabItem(label="Engagement", content=engagement_tab_content),
      ],
  )

  return Canvas(
      card_title=trend_name,
      card_description=summary,
      card_icon="query_stats",
      auto_open=True,
      children=[
          MaterialColumn(
              children=[
                  header_bar,
                  tabs,
              ]
          )
      ],
  )


@macro
def CampaignOverviewBoard(  # pylint: disable=invalid-name
    campaign_title: DynamicString,
    campaign_subtitle: DynamicString,
    plan_status: DynamicString = "Approved",
    creative_summary: DynamicString = "4 Concepts · 26 Adaptations",
    launch_summary: DynamicString = "2 Live Campaigns · 4 Active Channels",
    latest_update_title: DynamicString = (
        "Capture It Concept — Localization Complete"
    ),
    flagged_asset_title: DynamicString = (
        "Switch It Up IG Image Feed — Compliance Review Flag"
    ),
    spotlight_trend: DynamicString = (
        "Lego Dragon Ball Shenron Set (#11390) is surging! Integrating anime"
        " collector unboxing formats could boost creator engagement by 3.4x."
    ),
    spotlight_image_url: DynamicString = (
        "https://images.unsplash.com/photo-1558679908-541bcf1249ff?w=600"
    ),
) -> ComponentBuilderNode:
  """Campaign Studio Project Overview board (Status, Updates, Insights).

  Args:
    campaign_title: Active campaign project title.
    campaign_subtitle: Campaign objective or positioning statement.
    plan_status: Current approval status of the campaign plan.
    creative_summary: Summary of concepts and regional adaptations.
    launch_summary: Summary of live campaigns and active media channels.
    latest_update_title: Headline of the most recent creative milestone.
    flagged_asset_title: Headline of any asset requiring brand & compliance
      review.
    spotlight_trend: AI-surfaced cultural trend insight for the campaign.
    spotlight_image_url: Preview image URL for the trend spotlight card.

  Returns:
    A `MaterialColumn` containing the hero header and 3-card overview row.
  """
  status_card = MaterialCard(
      appearance="outlined",
      children=[
          MaterialColumn(
              children=[
                  MaterialText(text="Status", usage_hint="h4"),
                  MaterialDivider(),
                  MaterialRow(
                      justify="spaceBetween",
                      align="center",
                      children=[
                          MaterialText(text="Plan", usage_hint="subtitle2"),
                          MaterialText(text=plan_status, usage_hint="body2"),
                      ],
                  ),
                  MaterialRow(
                      justify="spaceBetween",
                      align="center",
                      children=[
                          MaterialText(text="Creative", usage_hint="subtitle2"),
                          MaterialText(
                              text=creative_summary, usage_hint="body2"
                          ),
                      ],
                  ),
                  MaterialRow(
                      justify="spaceBetween",
                      align="center",
                      children=[
                          MaterialText(text="Launches", usage_hint="subtitle2"),
                          MaterialText(text=launch_summary, usage_hint="body2"),
                      ],
                  ),
              ],
          )
      ],
  )

  updates_card = MaterialCard(
      appearance="outlined",
      children=[
          MaterialColumn(
              children=[
                  MaterialText(text="Updates", usage_hint="h4"),
                  MaterialDivider(),
                  MaterialRow(
                      align="center",
                      children=[
                          MaterialIcon(icon="check_circle", color="primary"),
                          MaterialText(
                              text=latest_update_title, usage_hint="body2"
                          ),
                      ],
                  ),
                  MaterialRow(
                      align="center",
                      children=[
                          MaterialIcon(icon="error", color="warn"),
                          MaterialText(
                              text=flagged_asset_title, usage_hint="body2"
                          ),
                      ],
                  ),
              ],
          )
      ],
  )

  insights_card = MaterialCard(
      appearance="outlined",
      children=[
          MaterialColumn(
              children=[
                  MaterialText(text="Insights", usage_hint="h4"),
                  MaterialText(text=spotlight_trend, usage_hint="body2"),
                  MaterialImage(
                      url=spotlight_image_url,
                      alt="Trend Spotlight Preview",
                      fit="cover",
                      rounded_corners=True,
                  ),
              ],
          )
      ],
  )

  return MaterialColumn(
      children=[
          MaterialCard(
              appearance="outlined",
              children=[
                  MaterialColumn(
                      children=[
                          MaterialRow(
                              align="center",
                              children=[
                                  MaterialIcon(
                                      icon="campaign", color="primary"
                                  ),
                                  MaterialText(
                                      text=campaign_title, usage_hint="h2"
                                  ),
                              ],
                          ),
                          MaterialText(
                              text=campaign_subtitle, usage_hint="body1"
                          ),
                      ],
                  )
              ],
          ),
          MaterialRow(
              justify="spaceBetween",
              align="stretch",
              children=[status_card, updates_card, insights_card],
          ),
      ],
  )


@macro
def TopTrendsBoard(  # pylint: disable=invalid-name
    location_value: DynamicString = "Global",
    audience_value: DynamicString = "AFOLs & Anime Collectors (18+)",
    product_value: DynamicString = "LEGO Icons Dragon Ball (#11390)",
    culture_trend_title: DynamicString = "Lego Dragon Ball Shenron Set",
    culture_trend_growth: DynamicString = "+520% Breakout",
    culture_trend_summary: DynamicString = (
        "LEGO's first official Dragon Ball collaboration (1,764-piece Eternal"
        " Dragon Shenron & Kid Goku set #11390) is driving massive unboxing and"
        " display comparison velocity across YouTube and TikTok."
    ),
    news_trend_title: DynamicString = "Coachella Lineup Reveal & Bose Open Gen2",
    news_trend_growth: DynamicString = "+310% Surge",
    news_trend_summary: DynamicString = (
        "Major entertainment and hardware launch moments are dominating 30-day"
        " search behavior alongside pop-culture collector drops."
    ),
    vega_spec: DynamicValue = DataBinding(path="/trends/vega_spec"),
) -> ComponentBuilderNode:
  """Campaign Studio 'Explore Trends' board with filters, cards, and VegaChart.

  Args:
    location_value: Selected geographic market filter.
    audience_value: Selected audience cohort filter.
    product_value: Selected product line filter.
    culture_trend_title: Top cultural trend headline.
    culture_trend_growth: Growth badge for the cultural trend.
    culture_trend_summary: Summary insight for the cultural trend.
    news_trend_title: Top news signal headline.
    news_trend_growth: Growth badge for the news signal.
    news_trend_summary: Summary insight for the news signal.
    vega_spec: Vega-Lite specification or DataBinding for search volume over
      time.

  Returns:
    A `MaterialColumn` with the filter bar, 2-column trend cards, and
    search volume `VegaChart`.
  """
  filter_row = MaterialRow(
      justify="spaceBetween",
      align="center",
      children=[
          MaterialSelect(
              label="Region",
              value=location_value,
              options=[
                  MaterialSelectOption(label="Global", value="Global"),
                  MaterialSelectOption(
                      label="United States", value="United States"
                  ),
                  MaterialSelectOption(label="LATAM", value="LATAM"),
              ],
          ),
          MaterialSelect(
              label="Audience",
              value=audience_value,
              options=[
                  MaterialSelectOption(
                      label="AFOLs & Anime Collectors (18+)",
                      value="AFOLs & Anime Collectors (18+)",
                  ),
                  MaterialSelectOption(
                      label="Gen Z & Millennial Sports Fans",
                      value="Gen Z & Millennial Sports Fans",
                  ),
              ],
          ),
          MaterialSelect(
              label="Product",
              value=product_value,
              options=[
                  MaterialSelectOption(
                      label="LEGO Icons Dragon Ball (#11390)",
                      value="LEGO Icons Dragon Ball (#11390)",
                  ),
                  MaterialSelectOption(
                      label="Google Pixel 10 Pro", value="Google Pixel 10 Pro"
                  ),
              ],
          ),
      ],
  )

  culture_card = TrendInsightCard(
      title=culture_trend_title,
      category="Launch",
      growth_badge=culture_trend_growth,
      summary=culture_trend_summary,
      action_event=Action(
          event=ActionEvent(
              name="click_trend",
              context={"trend_name": str(culture_trend_title)},
          )
      ),
  )
  news_card = TrendInsightCard(
      title=news_trend_title,
      category="News-based",
      growth_badge=news_trend_growth,
      summary=news_trend_summary,
      action_event=Action(
          event=ActionEvent(
              name="click_trend",
              context={"trend_name": str(news_trend_title)},
          )
      ),
  )

  chart_card = MaterialCard(
      appearance="outlined",
      children=[
          MaterialColumn(
              children=[
                  MaterialText(
                      text="Trend engagement over time (Last 30 days)",
                      usage_hint="h4",
                  ),
                  VegaChart(spec=vega_spec, height=280),
              ],
          )
      ],
  )

  return MaterialColumn(
      children=[
          filter_row,
          MaterialRow(
              justify="spaceBetween",
              align="stretch",
              children=[culture_card, news_card],
          ),
          chart_card,
      ],
  )


@macro
def PersonaInsightsCard(  # pylint: disable=invalid-name
    persona_name: DynamicString,
    segment_share: DynamicString,
    core_motivation: DynamicString,
    creative_hook: DynamicString,
    preferred_channels: DynamicString = (
        "YouTube Shorts, TikTok, Reddit r/lego, Instagram Reels"
    ),
    chat_action: Action = Action(
        event=ActionEvent(name="openPersonaSimulationChat")
    ),
) -> ComponentBuilderNode:
  """Campaign Studio 'Chat with Personas' audience insight & citation card.

  Args:
    persona_name: Name of the synthetic audience persona.
    segment_share: Addressable audience share or reach estimate.
    core_motivation: Primary emotional and functional driver.
    creative_hook: Recommended messaging angle for this persona.
    preferred_channels: Top media touchpoints for this segment.
    chat_action: Action dispatched when starting an interactive persona chat.

  Returns:
    A `MaterialCard` representing the synthetic persona profile and hooks.
  """
  if isinstance(chat_action, str):
    chat_action = Action(event=ActionEvent(name=chat_action))
  return MaterialCard(
      appearance="outlined",
      children=[
          MaterialColumn(
              children=[
                  MaterialRow(
                      justify="spaceBetween",
                      align="center",
                      children=[
                          MaterialRow(
                              align="center",
                              children=[
                                  MaterialIcon(
                                      icon="record_voice_over", color="primary"
                                  ),
                                  MaterialText(
                                      text=persona_name, usage_hint="h3"
                                  ),
                              ],
                          ),
                          MaterialText(
                              text=segment_share, usage_hint="subtitle2"
                          ),
                      ],
                  ),
                  MaterialDivider(),
                  MaterialText(text="Core Motivation", usage_hint="subtitle2"),
                  MaterialText(text=core_motivation, usage_hint="body1"),
                  MaterialText(
                      text="Recommended Creative Hook", usage_hint="subtitle2"
                  ),
                  MaterialText(text=creative_hook, usage_hint="body1"),
                  MaterialText(text=preferred_channels, usage_hint="caption"),
                  MaterialButton(
                      label="Simulate Persona Focus Group",
                      leading_icon="chat",
                      variant="raised",
                      color="primary",
                      action=chat_action,
                  ),
              ],
          )
      ],
  )


@macro
def CreativeBriefCard(  # pylint: disable=invalid-name
    brief_title: DynamicString,
    campaign_objective: DynamicString,
    target_audience: DynamicString,
    key_proposition: DynamicString,
    deliverables_summary: DynamicString,
    brand_guardrails: DynamicString = (
        "Maintain official brand and IP licensing tone: authentic,"
        " detail-celebrating, and grounded in verified product specs."
    ),
    approve_action: Action = Action(
        event=ActionEvent(name="approveCampaignBrief")
    ),
) -> ComponentBuilderNode:
  """Campaign Studio 'Generate Brief' structured campaign brief editor card.

  Args:
    brief_title: Title of the generated campaign brief document.
    campaign_objective: Measurable business and brand objective.
    target_audience: Primary and secondary audience definition.
    key_proposition: Single-minded value proposition (SMP).
    deliverables_summary: Required hero and adaptation deliverables.
    brand_guardrails: Tone of voice and brand/legal compliance guardrails.
    approve_action: Action dispatched when approving the brief for production.

  Returns:
    A `MaterialCard` containing the structured campaign brief and action bar.
  """
  if isinstance(approve_action, str):
    approve_action = Action(event=ActionEvent(name=approve_action))
  return MaterialCard(
      appearance="outlined",
      children=[
          MaterialColumn(
              children=[
                  MaterialRow(
                      justify="spaceBetween",
                      align="center",
                      children=[
                          MaterialRow(
                              align="center",
                              children=[
                                  MaterialIcon(
                                      icon="description", color="primary"
                                  ),
                                  MaterialText(
                                      text=brief_title, usage_hint="h3"
                                  ),
                              ],
                          ),
                          MaterialButton(
                              label="Approve Brief & Generate Assets",
                              leading_icon="check_circle",
                              variant="raised",
                              color="primary",
                              action=approve_action,
                          ),
                      ],
                  ),
                  MaterialDivider(),
                  MaterialText(
                      text="1. Campaign Objective", usage_hint="subtitle1"
                  ),
                  MaterialText(text=campaign_objective, usage_hint="body1"),
                  MaterialText(
                      text="2. Target Audience", usage_hint="subtitle1"
                  ),
                  MaterialText(text=target_audience, usage_hint="body1"),
                  MaterialText(
                      text="3. Key Value Proposition", usage_hint="subtitle1"
                  ),
                  MaterialText(text=key_proposition, usage_hint="body1"),
                  MaterialText(
                      text="4. Deliverables & Formats", usage_hint="subtitle1"
                  ),
                  MaterialText(text=deliverables_summary, usage_hint="body2"),
                  MaterialText(
                      text="5. Brand & Compliance Guardrails",
                      usage_hint="subtitle1",
                  ),
                  MaterialText(text=brand_guardrails, usage_hint="caption"),
              ],
          )
      ],
  )


@macro
def AssetApprovalCard(  # pylint: disable=invalid-name
    asset_title: DynamicString,
    channel_format: DynamicString,
    image_url: DynamicString,
    compliance_status: DynamicString,
    reviewer_notes: DynamicString,
    approve_action: Action = Action(
        event=ActionEvent(name="approveCreativeAsset")
    ),
) -> ComponentBuilderNode:
  """Campaign Studio 'Create, Adapt & Review Assets' compliance approval card.

  Args:
    asset_title: Creative concept or adaptation name.
    channel_format: Placement and aspect ratio (e.g., 'YouTube 16:9 Hero').
    image_url: Preview image URL for the generated asset.
    compliance_status: Brand & legal compliance review verdict.
    reviewer_notes: Detailed compliance and tone audit notes.
    approve_action: Action triggered when approving the asset for launch.

  Returns:
    A `MaterialCard` with visual preview, compliance audit verdict, and actions.
  """
  if isinstance(approve_action, str):
    approve_action = Action(event=ActionEvent(name=approve_action))
  return MaterialCard(
      appearance="outlined",
      children=[
          MaterialColumn(
              children=[
                  MaterialImage(
                      url=image_url,
                      alt=asset_title,
                      fit="cover",
                      rounded_corners=True,
                  ),
                  MaterialRow(
                      justify="spaceBetween",
                      align="center",
                      children=[
                          MaterialText(text=asset_title, usage_hint="h4"),
                          MaterialText(
                              text=channel_format, usage_hint="caption"
                          ),
                      ],
                  ),
                  MaterialRow(
                      align="center",
                      children=[
                          MaterialIcon(icon="verified_user", color="primary"),
                          MaterialText(
                              text=compliance_status, usage_hint="subtitle2"
                          ),
                      ],
                  ),
                  MaterialText(text=reviewer_notes, usage_hint="body2"),
                  MaterialRow(
                      justify="end",
                      children=[
                          MaterialButton(
                              label="Approve for Launch",
                              leading_icon="publish",
                              variant="raised",
                              color="primary",
                              action=approve_action,
                          ),
                      ],
                  ),
              ],
          )
      ],
  )


@macro
def CampaignOptimizationPanel(  # pylint: disable=invalid-name
    projected_roas: DynamicString = "5.6x (+28% vs. benchmark)",
    predicted_ctr: DynamicString = "4.2% (+85 bps)",
    brand_lift_forecast: DynamicString = "+12.8% Aided Recall",
    recommendations_path: DataBinding = DataBinding(
        path="/optimize/recommendations"
    ),
) -> ComponentBuilderNode:
  """Campaign Studio 'Optimize Assets & Run MMM' analytics and action table.

  Args:
    projected_roas: Return on ad spend forecast from Marketing Mix Modeling
      (MMM) simulation.
    predicted_ctr: Click-through rate forecast across creative variants.
    brand_lift_forecast: Predicted aided brand recall lift.
    recommendations_path: DataBinding to the optimization table rows.

  Returns:
    A `MaterialColumn` containing KPI summary cards and `MaterialTable`.
  """
  kpi_row = MaterialRow(
      justify="spaceBetween",
      align="stretch",
      children=[
          MaterialCard(
              appearance="outlined",
              children=[
                  MaterialColumn(
                      children=[
                          MaterialText(
                              text="Projected ROAS", usage_hint="caption"
                          ),
                          MaterialText(text=projected_roas, usage_hint="h3"),
                      ]
                  )
              ],
          ),
          MaterialCard(
              appearance="outlined",
              children=[
                  MaterialColumn(
                      children=[
                          MaterialText(
                              text="Predicted CTR", usage_hint="caption"
                          ),
                          MaterialText(text=predicted_ctr, usage_hint="h3"),
                      ]
                  )
              ],
          ),
          MaterialCard(
              appearance="outlined",
              children=[
                  MaterialColumn(
                      children=[
                          MaterialText(
                              text="MMM Brand Lift", usage_hint="caption"
                          ),
                          MaterialText(
                              text=brand_lift_forecast, usage_hint="h3"
                          ),
                      ]
                  )
              ],
          ),
      ],
  )

  table_card = MaterialCard(
      appearance="outlined",
      children=[
          MaterialColumn(
              children=[
                  MaterialText(
                      text="AI Creative & Budget Optimization Recommendations",
                      usage_hint="h4",
                  ),
                  MaterialTable(
                      columns=[
                          MaterialTableColumn(
                              header="Channel / Asset", field="channel"
                          ),
                          MaterialTableColumn(
                              header="Recommendation", field="recommendation"
                          ),
                          MaterialTableColumn(
                              header="Expected Impact", field="impact"
                          ),
                      ],
                      rows=recommendations_path,
                  ),
              ]
          )
      ],
  )

  return MaterialColumn(children=[kpi_row, table_card])


@macro
def CampaignStudioShell(  # pylint: disable=invalid-name
    campaign_title: DynamicString = "LEGO Icons x Dragon Ball: Shenron (#11390)",
    campaign_subtitle: DynamicString = (
        "Summon the Eternal Dragon — 1,764-Piece Collector Display Launch"
        " Campaign"
    ),
    location_filter: DynamicString = "Global",
    audience_filter: DynamicString = "AFOLs & Anime Collectors (18+)",
    product_filter: DynamicString = "LEGO Icons Dragon Ball (#11390)",
    persona_name: DynamicString = "The Nostalgic AFOL & Anime Shelf Curator",
    persona_motivation: DynamicString = (
        "Grew up watching Dragon Ball Z and seeks centerpiece-worthy"
        " 1,764-piece display builds with authentic Toei Animation details like"
        " Kid Goku on Flying Nimbus and the printed 2x8 Dragon Ball plaque."
    ),
    persona_hook: DynamicString = (
        "7 Dragon Balls. 1,764 Pieces. Summon Shenron to Your Display Shelf."
    ),
    brief_title: DynamicString = (
        "LEGO Icons Dragon Ball: Shenron & Goku (#11390) Master Brief"
    ),
    brief_objective: DynamicString = (
        "Drive 100% LEGO Insiders early-access sell-through on Nov 1 and +45%"
        " creator unboxing engagement across YouTube and TikTok for the Nov 4"
        " global launch."
    ),
    hero_asset_title: DynamicString = (
        "Summon the Dragon — 16:9 Coiled Shenron Build-Lapse & 9:16 Unboxing"
    ),
    hero_asset_image_url: DynamicString = (
        "https://images.unsplash.com/photo-1558679908-541bcf1249ff?w=600"
    ),
    hero_asset_compliance: DynamicString = (
        "Compliance Approved · 99% Toei Animation & LEGO Brand Match"
    ),
) -> ComponentBuilderNode:
  """Top-level 6-tab Campaign Studio workspace shell (`Canvas` + `MaterialTabs`).

  Composes `CampaignOverviewBoard`, `TopTrendsBoard`, `PersonaInsightsCard`,
  `CreativeBriefCard`, `AssetApprovalCard`, and `CampaignOptimizationPanel`
  into a single declarative macro that expands into 130+ primitive A2UI v1.0
  components.

  Args:
    campaign_title: Active campaign project title.
    campaign_subtitle: Campaign positioning subtitle.
    location_filter: Geographic market for Trend Explorer.
    audience_filter: Target segment for Trend Explorer.
    product_filter: Featured product for Trend Explorer.
    persona_name: Primary synthetic audience persona name.
    persona_motivation: Core emotional/functional driver for the persona.
    persona_hook: Recommended creative hook for the persona.
    brief_title: Master campaign brief document title.
    brief_objective: Primary measurable campaign objective.
    hero_asset_title: Featured creative asset title under review.
    hero_asset_image_url: Preview image URL for the hero creative asset.
    hero_asset_compliance: Brand & legal compliance status string.

  Returns:
    A `Canvas` root component tree containing the full multi-tab Campaign
    Studio.
  """
  header_bar = MaterialRow(
      justify="spaceBetween",
      align="center",
      style={"border": "1px solid #e5e7eb", "padding": "14px 24px"},
      children=[
          MaterialRow(
              align="center",
              children=[
                  MaterialIcon(icon="campaign", color="primary"),
                  MaterialText(text=campaign_title, usage_hint="h3"),
              ],
          ),
          MaterialRow(
              align="center",
              children=[
                  MaterialIconButton(
                      icon="push_pin",
                      aria_label="Pin Campaign Studio",
                      action=Action(
                          event=ActionEvent(name="pinCampaignStudio")
                      ),
                  ),
                  MaterialIconButton(
                      icon="close",
                      aria_label="Close Campaign Studio",
                      action=Action(
                          event=ActionEvent(name="closeCampaignStudio")
                      ),
                  ),
              ],
          ),
      ],
  )

  overview_tab = CampaignOverviewBoard(
      campaign_title=campaign_title,
      campaign_subtitle=campaign_subtitle,
  )
  trends_tab = TopTrendsBoard(
      location_value=location_filter,
      audience_value=audience_filter,
      product_value=product_filter,
  )
  personas_tab = PersonaInsightsCard(
      persona_name=persona_name,
      segment_share="42% of Target Reach (AFOLs & Anime Fans 18+)",
      core_motivation=persona_motivation,
      creative_hook=persona_hook,
  )
  brief_tab = CreativeBriefCard(
      brief_title=brief_title,
      campaign_objective=brief_objective,
      target_audience=audience_filter,
      key_proposition=persona_hook,
      deliverables_summary=(
          "4 Hero Concepts · 40 Creator Unboxing & Review Cutdowns (YouTube,"
          " TikTok, Reddit, Instagram Reels)"
      ),
  )
  assets_tab = AssetApprovalCard(
      asset_title=hero_asset_title,
      channel_format="YouTube 16:9 Early Review + TikTok 9:16 Dragon Scale Cut",
      image_url=hero_asset_image_url,
      compliance_status=hero_asset_compliance,
      reviewer_notes=(
          "Verified official LEGO Group x Toei Animation partnership credits,"
          " 1,764-piece set #11390 accuracy, and 18+ collector labeling."
      ),
  )
  optimize_tab = CampaignOptimizationPanel()

  tabs = MaterialTabs(
      active_tab=DataBinding(path="/active_tab_index"),
      tabs=[
          MaterialTabItem(label="Overview", content=overview_tab),
          MaterialTabItem(label="Explore Trends", content=trends_tab),
          MaterialTabItem(label="Personas", content=personas_tab),
          MaterialTabItem(label="Campaign Brief", content=brief_tab),
          MaterialTabItem(label="Assets & Approvals", content=assets_tab),
          MaterialTabItem(label="Optimize & MMM", content=optimize_tab),
      ],
  )

  return Canvas(
      card_title=campaign_title,
      card_description=campaign_subtitle,
      card_icon="campaign",
      auto_open=True,
      children=[
          MaterialColumn(
              children=[
                  header_bar,
                  tabs,
              ],
          )
      ],
  )


@macro
def AssetStudioCanvas(  # pylint: disable=invalid-name
    campaign_name: DynamicString = "Demand Gen (single image) — Labubu 2027",
    ad_format: DynamicString = "Demand Gen (single image)",
    brand_guideline: DynamicString = "Ads",
    language: DynamicString = "English (US)",
    headline: DynamicString = "Create Impact with Google Ads",
    description: DynamicString = (
        "Use Google Ads to help Labubu fans find your product in 2027."
    ),
    selected_variant_name: DynamicString = "Image_Horizontal_Variant3",
    selected_variant_dimensions: DynamicString = "1200 x 628",
    selected_variant_image_url: DynamicString = (
        "https://images.unsplash.com/photo-1558679908-541bcf1249ff?w=900"
    ),
    compliance_summary: DynamicString = "3 Critical · 2 Suggestion · 7 Aligned",
    ai_reasoning: DynamicString = (
        "This image showcases the product directly while highlighting campaign"
        " success through a simplified UI metric frame. By following the 'show,"
        " don't tell' principle and relying on a white background with core"
        " brand color accents, it captures attention for Demand Gen campaigns"
        " while staying strictly compliant with brand guidelines and no-face"
        " constraints."
    ),
) -> ComponentBuilderNode:
  """Demo Scenario 2 Creative Asset Studio (`Create & Review Assets`) A2UI v1.0 Canvas.

  Expands a single declarative `AssetStudioCanvas` macro node into a complete
  Creative Asset Studio surface featuring the multi-ratio variant preview,
  per-element
  feedback controls (`Image`, `Headline`, `Description`), and the 3-tab
  governance inspector (`Compliance` with 12 Brand/Legal checks, `Versions`
  with Drive/local upload, and `Details` with AI composition reasoning).

  Args:
    campaign_name: Asset group or campaign collection name.
    ad_format: Selected ad schema (e.g. 'Demand Gen (single image)').
    brand_guideline: Product Area brand guideline (e.g. 'Ads', 'Gemini').
    language: Active target language (from 82 supported languages).
    headline: Generated ad headline text.
    description: Generated ad description text.
    selected_variant_name: Active image variant identifier.
    selected_variant_dimensions: Pixel dimensions of the active variant.
    selected_variant_image_url: Preview image URL for the active variant.
    compliance_summary: Aggregated Brand & Legal compliance check summary.
    ai_reasoning: AI visual composition and brand compliance rationale.

  Returns:
    A `Canvas` root component tree representing the Scenario 2 Creative Asset
    Studio UI.
  """
  header_bar = MaterialRow(
      justify="spaceBetween",
      align="center",
      style={"border": "1px solid #dadce0", "padding": "14px 24px"},
      children=[
          MaterialRow(
              align="center",
              children=[
                  MaterialIcon(icon="palette", color="primary"),
                  MaterialColumn(
                      children=[
                          MaterialText(text=campaign_name, usage_hint="h3"),
                          MaterialText(
                              text=ad_format,
                              usage_hint="caption",
                          ),
                      ]
                  ),
              ],
          ),
          MaterialRow(
              align="center",
              children=[
                  MaterialText(text=brand_guideline, usage_hint="subtitle2"),
                  MaterialText(text=language, usage_hint="caption"),
                  MaterialButton(
                      label="Upload assets",
                      leading_icon="upload",
                      variant="raised",
                      color="primary",
                      action=Action(
                          event=ActionEvent(name="openUploadAssetsModal")
                      ),
                  ),
              ],
          ),
      ],
  )

  preview_card = MaterialCard(
      appearance="outlined",
      children=[
          MaterialColumn(
              children=[
                  MaterialImage(
                      url=selected_variant_image_url,
                      alt=selected_variant_name,
                      fit="cover",
                      rounded_corners=True,
                  ),
                  MaterialText(text=headline, usage_hint="h4"),
                  MaterialText(text=description, usage_hint="body1"),
                  MaterialRow(
                      justify="spaceBetween",
                      align="center",
                      children=[
                          MaterialText(
                              text=selected_variant_name, usage_hint="caption"
                          ),
                          MaterialText(
                              text=selected_variant_dimensions,
                              usage_hint="caption",
                          ),
                      ],
                  ),
              ]
          )
      ],
  )

  compliance_tab = MaterialCard(
      appearance="outlined",
      children=[
          MaterialColumn(
              children=[
                  MaterialRow(
                      justify="spaceBetween",
                      align="center",
                      children=[
                          MaterialText(
                              text="Brand Standards & Google Grade Guidance",
                              usage_hint="h4",
                          ),
                          MaterialButton(
                              label="Copy all",
                              leading_icon="content_copy",
                              variant="outlined",
                              action=Action(
                                  event=ActionEvent(name="copyAllCompliance")
                              ),
                          ),
                      ],
                  ),
                  MaterialText(text=compliance_summary, usage_hint="subtitle2"),
                  MaterialTable(
                      columns=[
                          MaterialTableColumn(
                              header="Audit Check", field="dimension"
                          ),
                          MaterialTableColumn(
                              header="Category", field="category"
                          ),
                          MaterialTableColumn(header="Status", field="status"),
                          MaterialTableColumn(
                              header="Guidance & Finding", field="finding"
                          ),
                      ],
                      rows=DataBinding(path="/compliance/checks"),
                  ),
              ]
          )
      ],
  )

  versions_tab = MaterialCard(
      appearance="outlined",
      children=[
          MaterialColumn(
              children=[
                  MaterialRow(
                      justify="spaceBetween",
                      align="center",
                      children=[
                          MaterialText(
                              text="Version History",
                              usage_hint="h4",
                          ),
                          MaterialButton(
                              label="Upload new version",
                              leading_icon="upload",
                              variant="outlined",
                              action=Action(
                                  event=ActionEvent(name="uploadNewVersion")
                              ),
                          ),
                      ],
                  ),
                  MaterialTable(
                      columns=[
                          MaterialTableColumn(
                              header="Version Prompt / Source", field="label"
                          ),
                          MaterialTableColumn(header="Flags", field="flags"),
                          MaterialTableColumn(
                              header="Timestamp", field="timestamp"
                          ),
                          MaterialTableColumn(header="State", field="state"),
                      ],
                      rows=DataBinding(path="/versions/history"),
                  ),
              ]
          )
      ],
  )

  details_tab = MaterialCard(
      appearance="outlined",
      children=[
          MaterialColumn(
              children=[
                  MaterialText(
                      text="Asset Details & Provenance", usage_hint="h4"
                  ),
                  MaterialText(
                      text=selected_variant_name, usage_hint="subtitle1"
                  ),
                  MaterialText(
                      text=selected_variant_dimensions, usage_hint="body2"
                  ),
                  MaterialText(text=brand_guideline, usage_hint="body2"),
                  MaterialDivider(),
                  MaterialText(text="Reasoning", usage_hint="subtitle2"),
                  MaterialText(text=ai_reasoning, usage_hint="body1"),
              ]
          )
      ],
  )

  inspector_tabs = MaterialTabs(
      active_tab=DataBinding(path="/active_tab_index"),
      tabs=[
          MaterialTabItem(label="Compliance", content=compliance_tab),
          MaterialTabItem(label="Versions", content=versions_tab),
          MaterialTabItem(label="Details", content=details_tab),
      ],
  )

  return Canvas(
      card_title=campaign_name,
      card_description=ad_format,
      card_icon="palette",
      auto_open=True,
      children=[
          MaterialColumn(
              children=[
                  header_bar,
                  preview_card,
                  inspector_tabs,
              ]
          )
      ],
  )


CAMPAIGN_STUDIO_MACROS: tuple[Callable[..., ComponentBuilderNode], ...] = (
    TrendInsightCard,
    TrendExplanationCanvas,
    CampaignOverviewBoard,
    TopTrendsBoard,
    PersonaInsightsCard,
    CreativeBriefCard,
    AssetApprovalCard,
    CampaignOptimizationPanel,
    CampaignStudioShell,
    AssetStudioCanvas,
)


def create_campaign_studio_expander(
    catalog: Mapping[str, Any] | None = None,
) -> MacroExpander:
  """Creates a `MacroExpander` pre-loaded with all Campaign Studio macros."""
  return MacroExpander(macros=CAMPAIGN_STUDIO_MACROS, catalog=catalog)
