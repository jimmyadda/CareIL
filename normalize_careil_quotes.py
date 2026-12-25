"""Normalize the product's paired quotation marks in CareIL source files.

Run from the project root: python normalize_careil_quotes.py
Apply the preview:        python normalize_careil_quotes.py --apply

HTML/Jinja markup, Python strings and JSON strings are handled separately.
Other source contexts are reported for manual review; no database is opened.
"""
from __future__ import annotations

import argparse
import ast
import io
import json
import os
import re
import tokenize
from pathlib import Path

# Exact product name only (no changes to other quotation marks).
NAME = "רגע לנשום"
PAIRS = re.compile(r'(?:[„“”״«»]|&(?:bdquo|ldquo|rdquo|laquo|raquo);|&#(?:8222|8220|8221|1524);|&#x(?:201e|201c|201d|05f4);)' + NAME + r'(?:[„“”״«»]|&(?:bdquo|ldquo|rdquo|laquo|raquo);|&#(?:8222|8220|8221|1524);|&#x(?:201e|201c|201d|05f4);)', re.IGNORECASE)
# HTML quote entities work in text and inside quoted HTML attributes.
HTML_REPLACEMENT = '&quot;' + NAME + '&quot;'
# Do not inject HTML entities into embedded raw code or template expressions.
RAW = re.compile(r'(<script\b[^>]*>.*?</script\s*>|<style\b[^>]*>.*?</style\s*>|\{\{.*?\}\}|\{%.*?%\}|\{#.*?#\})', re.I | re.S)
SKIP = {'.git','.venv','venv','env','node_modules','__pycache__','dist','build','vendor','site-packages','instance','migrations','backups'}
EXTS = {'.html','.htm','.jinja','.jinja2','.j2','.py','.js','.mjs','.ts','.jsx','.tsx','.css','.json','.sql','.txt','.md','.yaml','.yml'}

def html_source(text):
    return ''.join(part if i%2 else PAIRS.sub(HTML_REPLACEMENT,part)
                   for i,part in enumerate(RAW.split(text)))

def py_source(text):
    # Token positions, not reformatting; preserve whitespace and comments.
    lines=text.splitlines(keepends=True)
    offsets=[0]
    for line in lines: offsets.append(offsets[-1]+len(line))
    edits=[]
    for token in tokenize.generate_tokens(io.StringIO(text).readline):
        if token.type != tokenize.STRING or not PAIRS.search(token.string): continue
        q=re.match(r'(?i)^([rubf]*)(["\'])', token.string)
        if not q or any(x in q.group(1).lower() for x in ('r','b','f')): continue
        quote=q.group(2)
        replacement='"'+NAME+'"' if quote=="'" else '\\"'+NAME+'\\"'
        updated=PAIRS.sub(lambda _: replacement,token.string)
        # Ensure literal meaning after converting the marks.
        try:
            if ast.literal_eval(updated)!=PAIRS.sub('"'+NAME+'"',ast.literal_eval(token.string)): continue
        except (ValueError,SyntaxError,TypeError): continue
        start=offsets[token.start[0]-1]+token.start[1]
        end=offsets[token.end[0]-1]+token.end[1]
        edits.append((start,end,updated))
    for a,b,v in reversed(edits): text=text[:a]+v+text[b:]
    ast.parse(text)
    return text

def json_source(text):
    # Escape double quotes within JSON string literals; validate the result.
    json.loads(text)
    updated=PAIRS.sub(lambda _: '\\"'+NAME+'\\"',text)
    json.loads(updated)
    return updated

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply',action='store_true',help='Write changes (default: preview only)')
    parser.add_argument('--root',type=Path,default=Path.cwd(),help='Project root')
    args=parser.parse_args()
    root=args.root.resolve()
    modified=0; manual=0
    for directory, subdirs, files in os.walk(root):
        subdirs[:]=sorted(d for d in subdirs if d not in SKIP and not d.startswith('.') and not (Path(directory)/d).is_symlink())
        for name in sorted(files):
            p=Path(directory)/name
            if p.suffix.lower() not in EXTS or p.is_symlink() or p.resolve()==Path(__file__).resolve(): continue
            try:
                data=p.read_bytes()
                enc='utf-8-sig' if data.startswith(b'\xef\xbb\xbf') else 'utf-8'
                original=data.decode(enc)
            except (OSError,UnicodeError):continue
            if not PAIRS.search(original):continue
            result=original
            try:
                ext=p.suffix.lower()
                if ext in {'.html','.htm','.jinja','.jinja2','.j2'}:result=html_source(original)
                elif ext=='.py':result=py_source(original)
                elif ext=='.json':result=json_source(original)
            except (ValueError,SyntaxError,tokenize.TokenError,TypeError) as exc:
                print(f'REVIEW {p.relative_to(root)}: {exc}')
                result=original
            if result!=original:
                count=len(PAIRS.findall(original))-len(PAIRS.findall(result))
                print(f'{"UPDATED" if args.apply else "PLAN"} {p.relative_to(root)} ({count} replacements)')
                if args.apply:p.write_bytes(result.encode(enc))
                modified+=1
            for m in PAIRS.finditer(result):
                print(f'REVIEW {p.relative_to(root)}:{result.count(chr(10),0,m.start())+1} — embedded code or unsupported file type')
                manual+=1
    print(f'{"Updated" if args.apply else "Would update"} {modified} files; {manual} occurrences require manual review.')
    if not args.apply:print('Run again with --apply to write the changes.')
    return 0 if manual==0 else 1

if __name__=='__main__':raise SystemExit(main())
