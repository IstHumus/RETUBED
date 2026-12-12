"""A small JSON Schema (draft-07) validator, standard library only: enough of the draft for RecompLauncher's
recomplauncher.schema.json (type, enum, const, required, properties, additionalProperties, propertyNames, items,
minItems, maxItems, uniqueItems, minLength, pattern, minimum, maximum, exclusiveMinimum, allOf, anyOf, oneOf, not,
if/then/else, local $ref). Unknown keywords (format, default, description, deprecated, examples, ...) are ignored.

usage: python recomp/release/schema_check.py <schema.json> <document.json>    (exit 0 = valid; errors listed)

The schema itself is RecompLauncher's (GPL-3.0, https://recomplauncher.com/schema/recomplauncher.json); this project
does not carry a copy: give the downloaded file.
"""
import json
import re
import sys

_TYPES = {
    'object': lambda v: isinstance(v, dict),
    'array': lambda v: isinstance(v, list),
    'string': lambda v: isinstance(v, str),
    'integer': lambda v: isinstance(v, int) and not isinstance(v, bool) or (isinstance(v, float) and v.is_integer()),
    'number': lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    'boolean': lambda v: isinstance(v, bool),
    'null': lambda v: v is None,
}


def _eq(a, b):
    if isinstance(a, bool) or isinstance(b, bool):
        return type(a) is type(b) and a == b
    return a == b


class Validator:
    def __init__(self, schema):
        self.root = schema

    def resolve(self, ref):
        if not ref.startswith('#'):
            raise ValueError(f'only local $ref is supported: {ref}')
        node = self.root
        for part in ref[1:].split('/'):
            if part:
                node = node[part.replace('~1', '/').replace('~0', '~')]
        return node

    def errors(self, inst, schema=None, path='$'):
        schema = self.root if schema is None else schema
        out = []
        if schema is True or schema == {}:
            return out
        if schema is False:
            return [f'{path}: not allowed']
        if '$ref' in schema:
            return self.errors(inst, self.resolve(schema['$ref']), path)
        t = schema.get('type')
        if t is not None:
            ts = t if isinstance(t, list) else [t]
            if not any(_TYPES[x](inst) for x in ts):
                return [f'{path}: expected {"/".join(ts)}, got {type(inst).__name__}']
        if 'enum' in schema and not any(_eq(inst, e) for e in schema['enum']):
            out.append(f'{path}: {inst!r} is not one of {schema["enum"]}')
        if 'const' in schema and not _eq(inst, schema['const']):
            out.append(f'{path}: must be {schema["const"]!r}')
        if isinstance(inst, str):
            if 'minLength' in schema and len(inst) < schema['minLength']:
                out.append(f'{path}: shorter than {schema["minLength"]}')
            if 'pattern' in schema and not re.search(schema['pattern'], inst):
                out.append(f'{path}: {inst!r} does not match {schema["pattern"]}')
        if _TYPES['number'](inst):
            if 'minimum' in schema and inst < schema['minimum']:
                out.append(f'{path}: below {schema["minimum"]}')
            if 'maximum' in schema and inst > schema['maximum']:
                out.append(f'{path}: above {schema["maximum"]}')
            if 'exclusiveMinimum' in schema and inst <= schema['exclusiveMinimum']:
                out.append(f'{path}: not above {schema["exclusiveMinimum"]}')
        if isinstance(inst, list):
            if 'minItems' in schema and len(inst) < schema['minItems']:
                out.append(f'{path}: fewer than {schema["minItems"]} items')
            if 'maxItems' in schema and len(inst) > schema['maxItems']:
                out.append(f'{path}: more than {schema["maxItems"]} items')
            if schema.get('uniqueItems'):
                seen = [json.dumps(x, sort_keys=True) for x in inst]
                if len(seen) != len(set(seen)):
                    out.append(f'{path}: items not unique')
            if isinstance(schema.get('items'), dict):
                for i, x in enumerate(inst):
                    out += self.errors(x, schema['items'], f'{path}[{i}]')
        if isinstance(inst, dict):
            for k in schema.get('required', []):
                if k not in inst:
                    out.append(f'{path}: missing {k!r}')
            props = schema.get('properties', {})
            for k, v in inst.items():
                if k in props:
                    out += self.errors(v, props[k], f'{path}.{k}')
                elif 'additionalProperties' in schema:
                    ap = schema['additionalProperties']
                    if ap is False:
                        out.append(f'{path}: unknown key {k!r}')
                    elif isinstance(ap, dict):
                        out += self.errors(v, ap, f'{path}.{k}')
                if 'propertyNames' in schema:
                    out += self.errors(k, schema['propertyNames'], f'{path}.<key {k}>')
        for sub in schema.get('allOf', []):
            out += self.errors(inst, sub, path)
        if 'anyOf' in schema and not any(not self.errors(inst, s, path) for s in schema['anyOf']):
            out.append(f'{path}: matches none of anyOf')
        if 'oneOf' in schema and sum(1 for s in schema['oneOf'] if not self.errors(inst, s, path)) != 1:
            out.append(f'{path}: does not match exactly one of oneOf')
        if 'not' in schema and not self.errors(inst, schema['not'], path):
            out.append(f'{path}: matches a schema it must not match')
        if 'if' in schema:
            if not self.errors(inst, schema['if'], path):
                if 'then' in schema:
                    out += self.errors(inst, schema['then'], path)
            elif 'else' in schema:
                out += self.errors(inst, schema['else'], path)
        return out


def validate(schema, doc):
    return Validator(schema).errors(doc)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2:
        print(__doc__)
        return 2
    schema = json.load(open(argv[0], encoding='utf-8'))
    doc = json.load(open(argv[1], encoding='utf-8'))
    errs = validate(schema, doc)
    for e in errs:
        print('INVALID', e)
    print(f'{argv[1]}: ' + ('valid' if not errs else f'{len(errs)} errors'))
    return 1 if errs else 0


if __name__ == '__main__':
    sys.exit(main())
