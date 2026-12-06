# -*- coding: utf-8 -*-
"""打印每卷目录页，用于核对篇目与起始印刷页码。"""
import sys
import fitz

sys.stdout.reconfigure(encoding='utf-8', errors='replace')

VOLS = [
    ('第二卷', (0, 10)),
    ('第三卷', (0, 10)),
    ('第四卷', (0, 10)),
]


def main():
    for name, (a, b) in VOLS:
        path = f'C:/Users/Cloud-gemein/Downloads/马克思恩格斯选集{name}.pdf'
        doc = fitz.open(path)
        print(f'\n{"="*60}\n{name}  共 {doc.page_count} 页\n{"="*60}')
        for i in range(a, min(b, doc.page_count)):
            text = doc[i].get_text().strip()
            print(f'\n----- PDF index {i} -----')
            print(text[:2000])
        doc.close()


if __name__ == '__main__':
    main()
