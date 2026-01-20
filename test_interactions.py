#!/usr/bin/env python3
import requests

def test_qa_page():
    response = requests.get('http://127.0.0.1:8000/qa/')

    # Check if the page loads
    print(f"Status: {response.status_code}")

    # Check for JavaScript execution
    if '问答页面JavaScript开始加载' in response.text:
        print("✓ JavaScript is executing")
    else:
        print("✗ JavaScript not executing")

    # Check for DOMContentLoaded
    if 'DOMContentLoaded' in response.text:
        print("✓ DOMContentLoaded listener present")
    else:
        print("✗ DOMContentLoaded listener missing")

    # Check for button elements
    content = response.text
    if 'data-order="latest"' in content:
        print("✓ Latest button exists")
    else:
        print("✗ Latest button missing")

    if 'data-order="hot"' in content:
        print("✓ Hot button exists")
    else:
        print("✗ Hot button missing")

    if 'id="btn-post"' in content:
        print("✓ Post button exists")
    else:
        print("✗ Post button missing")

    # Check for event listeners in JavaScript
    if 'addEventListener("click"' in content:
        print("✓ Event listeners code present")
    else:
        print("✗ Event listeners code missing")

if __name__ == '__main__':
    test_qa_page()