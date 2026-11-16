import sys
import hashlib, xml.etree.ElementTree as ET

if len(sys.argv) < 2 and sys.stdin.isatty():
    print('Usage:')
    print('python3 generate_page_signature.py "$CURR_SOURCE"')
    print('python3 generate_page_signature.py < "$CURR_SOURCE"')
    sys.exit(1)

# take the argument if present, otherwise read from stdin
xml_data = sys.argv[1] if len(sys.argv) > 1 else sys.stdin.read()

root = ET.fromstring(xml_data)

# 1. concatenate signature of interactive controls on screen
elements = []
for elem in root.iter():
    elem_type = elem.tag
    # maybe we should consider other static, element types that identify the page more uniquely
    if elem_type in ["XCUIElementTypeButton", "XCUIElementTypeCell", "XCUIElementTypeLink"]:
        name = elem.attrib.get("name", "")
        elements.append(f"{elem_type}:{name}")
        
# 2. Create MD5 hash representing screen layout state
raw_signature = ",".join(sorted(elements))

# 3. direct result to stdout for use in shell scripts
print(hashlib.md5(
    raw_signature.encode("utf-8")).hexdigest()[:10])
