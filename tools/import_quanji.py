# -*- coding: utf-8 -*-
"""将「马克思恩格斯全集」50 卷 PDF 从下载目录导入网站。

用法（在 marx-library 目录下）：
    C:/Users/Cloud-gemein/python-sdk/python3.13.2/python.exe tools/import_quanji.py
"""
import os
import re
import shutil
import glob

SRC = r'C:/Users/Cloud-gemein/Downloads'
DST = r'C:/Users/Cloud-gemein/marx-library/docs/downloads'
OUT = r'C:/Users/Cloud-gemein/marx-library/docs/books/quanji/index.md'

DIGITS = {'一': 1, '二': 2, '三': 3, '四': 4, '五': 5,
          '六': 6, '七': 7, '八': 8, '九': 9}
# 分册排序：上/下 或 一/二/三
PART_ORDER = {'上': 0, '下': 1, '一': 0, '二': 1, '三': 2}


def cn_to_int(s):
    if '十' not in s:
        return DIGITS.get(s, 0)
    left, _, right = s.partition('十')
    tens = DIGITS.get(left, 1) if left else 1
    ones = DIGITS.get(right, 0) if right else 0
    return tens * 10 + ones


def parse(fname):
    base = fname[len('马克思恩格斯全集'):-len('.pdf')]
    m = re.match(r'第(.+?)卷(?:（(.+?)）)?$', base)
    if not m:
        raise ValueError('无法解析文件名: %s' % fname)
    numeral = m.group(1)
    part = m.group(2)
    return cn_to_int(numeral), '第' + numeral + '卷', part


files = sorted(glob.glob(os.path.join(SRC, '马克思恩格斯全集*.pdf')))
vols = {}
for f in files:
    num, vol, part = parse(os.path.basename(f))
    vols.setdefault(num, []).append((vol, part, f))

# 复制文件
for f in files:
    shutil.copy2(f, os.path.join(DST, os.path.basename(f)))

print('共 %d 个文件，%d 卷' % (len(files), len(vols)))
for num in sorted(vols):
    parts = sorted(vols[num], key=lambda x: PART_ORDER.get(x[1], 0))
    print('  %s: %s' % (parts[0][0], '、'.join(p[1] for p in parts) if parts[0][1] else '单册'))


def rel_pdf(f):
    return '../../downloads/' + os.path.basename(f)


def btn_online(rel):
    return ('<a class="md-button md-button--primary" '
            'href="../../pdfjs/web/viewer.html?file=%s" target="_blank">在线阅读</a>' % rel)


def btn_download(rel):
    return '<a class="md-button" href="%s" download>下载 PDF</a>' % rel


lines = []
lines.append('# 马克思恩格斯全集')
lines.append('')
lines.append('<div class="book-header">')
lines.append('  <img src="../../assets/马克思恩格斯全集.webp" alt="马克思恩格斯全集 封面">')
lines.append('  <div class="meta">')
lines.append('    <p><strong>编者</strong>：中共中央马克思恩格斯列宁斯大林著作编译局</p>')
lines.append('    <p><strong>收录</strong>：五十卷，马克思、恩格斯全部著作、书信及手稿</p>')
lines.append('  </div>')
lines.append('</div>')
lines.append('')
lines.append('---')
lines.append('')
lines.append('## 选择卷本')
lines.append('')
lines.append('<div class="volume-list">')
lines.append('')

for num in sorted(vols):
    parts = sorted(vols[num], key=lambda x: PART_ORDER.get(x[1], 0))
    vol_name = parts[0][0]
    lines.append('<div class="volume-item">')
    lines.append('  <div class="volume-info">')
    lines.append('    <div class="volume-title">%s</div>' % vol_name)
    lines.append('  </div>')
    if len(parts) == 1:
        rel = rel_pdf(parts[0][2])
        lines.append('  <div class="volume-actions">')
        lines.append('    %s' % btn_online(rel))
        lines.append('    %s' % btn_download(rel))
        lines.append('  </div>')
    else:
        lines.append('  <div class="volume-actions volume-parts">')
        for _, part, f in parts:
            rel = rel_pdf(f)
            lines.append('    <div class="volume-part">')
            lines.append('      <span class="volume-part-label">%s</span>' % part)
            lines.append('      %s' % btn_online(rel))
            lines.append('      %s' % btn_download(rel))
            lines.append('    </div>')
        lines.append('  </div>')
    lines.append('</div>')
    lines.append('')

lines.append('</div>')
lines.append('')

os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, 'w', encoding='utf-8') as fh:
    fh.write('\n'.join(lines))
print('已生成: %s' % OUT)
