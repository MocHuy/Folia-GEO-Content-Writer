"""LLM wire schema adaptation, provider error types and boundary validators.

Isolates wire-format transformations from provider client and runtime dispatchers,
preventing circular dependencies between backend.llm.provider and backend.llm.client.
"""
from copy import deepcopy
from itertools import islice
from typing import Any, Dict, List, Optional
from jsonschema import Draft202012Validator


class ProviderError(ValueError):
    """Only application-authored messages may cross the provider boundary."""
    def __init__(
        self,
        code: str,
        message: str,
        http_status: Optional[int] = None,
        diagnostics: Optional[Dict[str, Any]] = None,
        diagnostic_status: Optional[Dict[str, Any]] = None,
        schema_issues: Optional[List[Dict[str, Any]]] = None,
        *,
        details: Optional[List[Dict[str, Any]]] = None,
        output: Any = None,
    ):
        super().__init__(message)
        self.code = code
        self.http_status = http_status
        self.diagnostics = safe_error_identifiers(diagnostics)
        self.schema_issues = schema_issues or []
        self.diagnostic_status = (
            safe_diagnostic_status(diagnostic_status)
            if diagnostic_status is not None
            else {
                'state': (
                    'response_received'
                    if http_status is not None
                    else 'no_http_response'
                    if code in (
                        'connection', 'timeout', 'timeout_connect',
                        'timeout_read', 'timeout_write', 'timeout_pool'
                    )
                    else 'metadata_unavailable'
                ),
                'fields': {},
            }
        )
        self.details = details or []
        self.output = output


# Allowed safe error identifiers across boundaries
HTTP_ERROR_CODES = frozenset({
    'invalid_request_body', 'invalid_path', 'invalid_api_key', 'api_key_is_blocked',
    'api_key_is_not_allowed', 'data_residency_region_mismatch', 'too_many_requests',
    'usage_limit_exceeded', 'payload_too_large', 'internal_server_error', 'unknown_error',
    'gateway_timeout', 'context_length_exceeded', 'model_not_found',
    'invalid_json_schema', 'unsupported_parameter', 'invalid_value',
})
HTTP_ERROR_TYPES = frozenset({
    'invalid_request_error', 'authentication_error',
    'permission_error', 'rate_limit_error', 'server_error'
})
HTTP_ERROR_PARAMS = frozenset({
    'model', 'messages', 'reasoning_effort', 'max_tokens', 'temperature',
    'response_format', 'response_format.json_schema', 'response_format.json_schema.name',
    'response_format.json_schema.strict', 'response_format.json_schema.schema'
})


def safe_error_identifiers(error: Optional[Dict[str, Any]]) -> Dict[str, str]:
    if not isinstance(error, dict):
        return {}
    result = {}
    for key, allowed in (('code', HTTP_ERROR_CODES), ('type', HTTP_ERROR_TYPES), ('param', HTTP_ERROR_PARAMS)):
        value = error.get(key)
        if isinstance(value, str) and value in allowed:
            result[key] = value
    return result


DIAGNOSTIC_STATES = frozenset({
    'available', 'partial', 'fields_filtered', 'fields_missing',
    'not_json', 'error_object_missing', 'body_too_large', 'not_available', 'no_http_response',
    'response_received', 'metadata_unavailable'
})
FIELD_STATES = frozenset({'retained', 'missing', 'null', 'empty', 'wrong_type', 'filtered'})


def safe_diagnostic_status(value: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not isinstance(value, dict) or not isinstance(value.get('state'), str) or value['state'] not in DIAGNOSTIC_STATES:
        return {'state': 'not_available', 'fields': {}}
    fields = value.get('fields', {})
    return {
        'state': value['state'],
        'fields': {
            k: v
            for k, v in fields.items()
            if k in ('code', 'type', 'param') and isinstance(v, str) and v in FIELD_STATES
        } if isinstance(fields, dict) else {},
    }


def inspect_http_error(response: Any) -> Dict[str, Any]:
    """Explain empty diagnostics using fixed states; never return upstream text."""
    def result(state, fields=None, identifiers=None):
        return {'identifiers': identifiers or {}, 'status': {'state': state, 'fields': fields or {}}}

    if len(response.content) > 65_536:
        return result('body_too_large')
    try:
        envelope = response.json()
    except (ValueError, RecursionError):
        return result('not_json')
    error = envelope.get('error') if isinstance(envelope, dict) else None
    if not isinstance(error, dict):
        return result('error_object_missing')
    identifiers = safe_error_identifiers(error)
    fields = {}
    for key in ('code', 'type', 'param'):
        if key not in error:
            fields[key] = 'missing'
        elif error[key] is None:
            fields[key] = 'null'
        elif not isinstance(error[key], str):
            fields[key] = 'wrong_type'
        elif not error[key].strip():
            fields[key] = 'empty'
        elif key in identifiers:
            fields[key] = 'retained'
        else:
            fields[key] = 'filtered'
    state = (
        ('available' if len(identifiers) == 3 else 'partial')
        if identifiers
        else ('fields_filtered' if any(v in ('filtered', 'wrong_type') for v in fields.values()) else 'fields_missing')
    )
    return result(state, fields, identifiers)


def http_error_diagnostics(response: Any) -> Dict[str, str]:
    """Compatibility helper for consumers that only need safe identifiers."""
    return inspect_http_error(response)['identifiers']


def safe_schema_issues(issues: Any, schema: Dict[str, Any]) -> List[Dict[str, str]]:
    """Only schema-owned names and numeric indices may appear in diagnostics."""
    def nodes(node, depth=0):
        if not isinstance(node, dict) or depth > 20:
            return []
        res = [node]
        ref = node.get('$ref', '')
        if isinstance(ref, str) and ref.startswith('#/'):
            target = schema
            for part in ref[2:].split('/'):
                target = target.get(part.replace('~1', '/').replace('~0', '~'), {}) if isinstance(target, dict) else {}
            res += nodes(target, depth + 1)
        for keyword in ('anyOf', 'oneOf', 'allOf'):
            for child in node.get(keyword, []):
                res += nodes(child, depth + 1)
        return res

    def safe_path(path):
        current, safe = nodes(schema), []
        for part in path.split('/')[1:]:
            if part == '' and path == '/':
                break
            name = part.replace('~1', '/').replace('~0', '~')
            properties = [n['properties'][name] for n in current if name in n.get('properties', {})]
            arrays = [n for n in current if n.get('type') == 'array' or 'items' in n or 'prefixItems' in n]
            if properties:
                safe.append(part)
                current = [child for prop in properties for child in nodes(prop)]
            elif arrays and part.isascii() and part.isdigit() and len(part) <= 10:
                safe.append(part)
                children = []
                for array in arrays:
                    items = array.get('prefixItems', array.get('items'))
                    if isinstance(items, list):
                        items = items[int(part)] if int(part) < len(items) else {}
                    children += nodes(items)
                current = children
            else:
                safe.append('*')
                current = []
        return '/' + '/'.join(safe)

    result = []
    for item in islice(issues, 50):
        keyword = item.get('keyword')
        path = item.get('path')
        if keyword not in Draft202012Validator.VALIDATORS or not isinstance(path, str):
            continue
        path = safe_path(path)
        issue = dict(code='schema_' + keyword, path=path, keyword=keyword)
        if issue not in result:
            result.append(issue)
    return result


def repair_data(data: Dict[str, Any], error: Any, output: Any = None) -> Dict[str, Any]:
    """Attach repair metadata for bounded JSON retry workflows."""
    import json
    previous = output if output is not None else getattr(error, 'output', None)
    return {
        **data,
        'repair': {
            'message': str(error),
            'errors': getattr(error, 'details', []),
            'previous_output': (
                json.dumps(previous, ensure_ascii=False)[:32000]
                if previous is not None
                else None
            ),
        },
    }


def validate(
    schema: Dict[str, Any],
    data: Any,
    label: str = 'LLM output',
    *,
    http_status: Optional[int] = None,
    invalid_output_observer: Any = None,
) -> Any:
    """Validate JSON data against a Draft2020-12 schema, raising ProviderError on violation."""
    errors = list(islice(Draft202012Validator(schema).iter_errors(data), 50))
    if errors:
        details = [
            {'path': '.'.join(map(str, error.path)) or '$', 'rule': error.validator, 'expected': error.validator_value}
            for error in errors[:8]
        ]
        issues = safe_schema_issues(
            [
                dict(
                    keyword=e.validator,
                    path='/' + '/'.join(str(p).replace('~', '~0').replace('/', '~1') for p in e.absolute_path),
                )
                for e in errors
            ],
            schema,
        )
        if invalid_output_observer is not None:
            try:
                invalid_output_observer(data)
            except Exception:
                pass
        raise ProviderError(
            'invalid_output',
            'AI trả kết quả không đúng cấu trúc JSON yêu cầu.',
            http_status=http_status,
            schema_issues=issues,
            details=details,
            output=data,
        ) from None
    return data


def provider_request_schema(schema: Dict[str, Any]) -> Dict[str, Any]:
    """Adapt only the wire copy; the original remains the validation contract."""
    result = deepcopy(schema)

    def visit(node):
        if not isinstance(node, dict):
            return
        node.pop('uniqueItems', None)
        if node.get('pattern') == r'\S':
            node.pop('pattern')
        for keyword in ('properties', 'patternProperties', '$defs', 'definitions', 'dependentSchemas'):
            children = node.get(keyword)
            if isinstance(children, dict):
                for child in children.values():
                    visit(child)
        for keyword in (
            'items', 'additionalItems', 'contains', 'additionalProperties',
            'unevaluatedItems', 'unevaluatedProperties', 'propertyNames',
        ):
            child = node.get(keyword)
            if isinstance(child, dict):
                visit(child)
        for keyword in ('allOf', 'anyOf', 'oneOf', 'prefixItems'):
            children = node.get(keyword)
            if isinstance(children, list):
                for child in children:
                    visit(child)
        for keyword in ('if', 'then', 'else', 'not'):
            child = node.get(keyword)
            if isinstance(child, dict):
                visit(child)

    visit(result)
    return result
