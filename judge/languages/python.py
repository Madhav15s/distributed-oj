PYTHON = {
    "filename": "main.py",
    # Syntax errors surface as a compile error instead of a runtime error.
    "compile": [
        "python3",
        "-c",
        "import sys, traceback\n"
        "try:\n"
        "    compile(open('main.py', encoding='utf-8').read(), 'main.py', 'exec')\n"
        "except SyntaxError as exc:\n"
        "    sys.stderr.write(''.join(traceback.format_exception_only(exc)))\n"
        "    sys.exit(1)\n",
    ],
    "run": ["python3", "-S", "main.py"],
    "time_factor": 1.0,
    "time_extra_ms": 0,
    "cap_address_space": True,
}
