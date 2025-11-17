import json
import sys
from argparse import ArgumentParser, FileType


def describe_array(prop: dict) -> str:
    extra = ""
    if "items" in prop:
        unique_qualifier = ""
        if "uniqueItems" in prop:
            unique_qualifier = "unique" if prop["uniqueItems"] else "non-unique"
        item_type = describe_type(prop["items"])
        extra = " ".join(filter(bool, ["of", unique_qualifier, item_type, "items"]))
    return extra


def describe_number(prop: dict) -> str:
    extra = []
    if "minimum" in prop:
        extra.append(f">= {prop['minimum']}")
    if "maximum" in prop:
        extra.append(f"<= {prop['maximum']}")
    return ",".join(extra)


EXTRA_DESCRIPTORS = {
    "array": describe_array,
    "number": describe_number,
}


def describe_type(prop: dict) -> str:
    prop_type = prop["type"]
    types = prop_type if isinstance(prop_type, list) else [prop_type]
    if "null" in types:
        types.remove("null")
    if len(types) == 1:
        prop_type = types[0]
    parts = [f"`{prop_type}`"]
    for option in types:
        if option in EXTRA_DESCRIPTORS:
            parts.append(EXTRA_DESCRIPTORS[option](prop))
    if "enum" in prop:
        allowed_values = [f"`{value!r}`" for value in prop["enum"]]
        parts.append("(one of: " + ", ".join(allowed_values) + ")")
    return " ".join(parts)


def convert_schema(schema: dict, source: str=None) ->str:
    """Convert a JSON schema to Markdown documentation.
    
    Args:
        schema: The JSON schema to convert
        source: Optional source filename for the schema
    
    Returns:
        A Markdown formatted string describing the schema
    """
    lines = []
    
    if source:
        lines.append(f"# Schema Documentation: `{source}`\n")
    else:
        lines.append("# Schema Documentation\n")
    
    if "title" in schema:
        lines.append(f"**Title:** {schema['title']}\n")
    if "description" in schema:
        lines.append(f"**Description:** {schema['description']}\n")
    
    if "properties" in schema:
        lines.append("\n## Properties\n")
        lines.append("| Property | Type | Description | Required |")
        lines.append("|----------|------|-------------|----------|")
        
        required_props = schema.get("required", [])
        
        for prop_name, prop_details in schema["properties"].items():
            prop_type = describe_type(prop_details)
            description = prop_details.get("description", "")
            required = "Yes" if prop_name in required_props else "No"
            lines.append(f"| `{prop_name}` | {prop_type} | {description} | {required} |")
    
    if "definitions" in schema:
        lines.append("\n## Definitions\n")
        for def_name, def_details in schema["definitions"].items():
            lines.append(f"\n### {def_name}\n")
            if "description" in def_details:
                lines.append(f"{def_details['description']}\n")
            
            if "properties" in def_details:
                lines.append("\n| Property | Type | Description | Required |")
                lines.append("|----------|------|-------------|----------|")
                
                required_props = def_details.get("required", [])
                
                for prop_name, prop_details in def_details["properties"].items():
                    prop_type = describe_type(prop_details)
                    description = prop_details.get("description", "")
                    required = "Yes" if prop_name in required_props else "No"
                    lines.append(f"| `{prop_name}` | {prop_type} | {description} | {required} |")
    
    return "\n".join(lines)


def main(argv):
    parser = ArgumentParser()
    parser.add_argument("schema", type=FileType())
    parser.add_argument("markdown", type=FileType("w+"), default=sys.stdout)
    arguments = parser.parse_args(argv[1:])
    schema = json.loads(arguments.schema.read())
    markdown = convert_schema(schema, source=arguments.schema.name)
    arguments.markdown.write(markdown)


if __name__ == "__main__":
    main(sys.argv)
