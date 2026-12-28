r"""Make the offline wrapper files for the OCR library and write SHA256SUMS.txt.

Why wrappers: a page opened by double-click (file://) may not fetch() files or start a
Web Worker from a file path in Chrome. A <script> tag still works. So each file that the
OCR worker needs is wrapped as a small script that stores the file's content in
window.__PCM_LIB[name] (text as a JSON string, binary as base64). The page then makes
blob: URLs from these strings and runs Tesseract.js from them, with no network.

Inputs (official files, already in lib/, see README 'Libraries'):
  tesseract-worker.min.js, tesseract-core-simd-lstm.wasm.js, eng.traineddata.gz
Writes:
  lib/wrap-tess-worker.js, lib/wrap-tess-core.js, lib/wrap-eng-data.js, lib/SHA256SUMS.txt

Run:  python -I build_lib_wrappers.py
"""
import base64
import hashlib
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.normpath(os.path.join(HERE, '..', 'lib'))

WRAP = [
    ('wrap-tess-worker.js', 'tess-worker', 'tesseract-worker.min.js', 'text'),
    ('wrap-tess-core.js', 'tess-core', 'tesseract-core-simd-lstm.wasm.js', 'text'),
    ('wrap-eng-data.js', 'eng-data', 'eng.traineddata.gz', 'base64'),
]


def main():
    for out, key, src, how in WRAP:
        raw = open(os.path.join(LIB, src), 'rb').read()
        if how == 'text':
            payload = json.dumps(raw.decode('utf-8'))
        else:
            payload = json.dumps(base64.b64encode(raw).decode('ascii'))
        payload = payload.replace('</', r'<\/')
        with open(os.path.join(LIB, out), 'w', encoding='utf-8', newline='\n') as f:
            f.write('/* Wrapper made by tools/build_lib_wrappers.py from lib/%s (unchanged content, %s). */\n' % (src, how))
            f.write('(window.__PCM_LIB = window.__PCM_LIB || {})[%s] = %s;\n' % (json.dumps(key), payload))
    lines = []
    for name in sorted(os.listdir(LIB)):
        if name == 'SHA256SUMS.txt':
            continue
        h = hashlib.sha256(open(os.path.join(LIB, name), 'rb').read()).hexdigest()
        lines.append('%s  %s  (%d bytes)' % (h, name, os.path.getsize(os.path.join(LIB, name))))
    with open(os.path.join(LIB, 'SHA256SUMS.txt'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(lines) + '\n')
    print('\n'.join(lines))


if __name__ == '__main__':
    main()
