# -*- coding: utf-8 -*-
"""
从《马克思恩格斯选集》第一卷 PDF 提取正文，按篇目切分，生成 Markdown。

关键事实（已探查验证）：
- 正文印刷页码与 PDF 页 index 的偏移为 +15（印刷页 1 = PDF index 16）
- 页眉（篇名）位于 y < 76，页脚页码位于 y > 555，正文在 76~555 之间
- 文本层含少量私用区(PUA)字符，需剔除
"""
import re
import os
import fitz

PDF = r"C:/Users/Cloud-gemein/Downloads/马克思恩格斯选集第一卷.pdf"
OUT = r"C:/Users/Cloud-gemein/marx-library/docs/works"

HEADER_Y = 76    # y1 < HEADER_Y 视为页眉
FOOTER_Y = 555   # y0 > FOOTER_Y 视为页脚页码

# 篇目清单：(slug, 标题, 作者, 起始印刷页, 结束印刷页)
WORKS = [
    ("黑格尔法哲学批判导言", "《黑格尔法哲学批判》导言", "卡·马克思", 1, 16),
    ("国民经济学批判大纲", "国民经济学批判大纲", "弗·恩格斯", 17, 48),
    ("1844年经济学哲学手稿", "１８４４年经济学哲学手稿（节选）", "卡·马克思", 49, 63),
    ("英国工人阶级状况", "英国工人阶级状况（节选）", "弗·恩格斯", 64, 132),
    ("关于费尔巴哈的提纲", "关于费尔巴哈的提纲", "卡·马克思", 133, 140),
    ("德意志意识形态", "德意志意识形态（节选）", "卡·马克思和弗·恩格斯", 141, 215),
    ("哲学的贫困", "哲学的贫困（节选）", "卡·马克思", 216, 275),
    ("共产主义者和卡尔海因岑", "共产主义者和卡尔·海因岑", "弗·恩格斯", 276, 294),
    ("共产主义原理", "共产主义原理", "弗·恩格斯", 295, 312),
    ("关于波兰的演说", "关于波兰的演说", "卡·马克思和弗·恩格斯", 313, 316),
    ("雇佣劳动与资本", "雇佣劳动与资本", "卡·马克思", 317, 359),
    ("关于自由贸易问题的演说", "关于自由贸易问题的演说", "卡·马克思", 360, 375),
    ("共产党宣言", "共产党宣言", "卡·马克思和弗·恩格斯", 376, 435),
    ("危机和反革命", "危机和反革命", "卡·马克思", 436, 439),
    ("资产阶级和反革命", "资产阶级和反革命", "卡·马克思", 440, 444),
    ("1848年至1850年的法兰西阶级斗争", "１８４８年至１８５０年的法兰西阶级斗争", "卡·马克思", 445, 552),
    ("共产主义者同盟中央委员会告同盟书", "共产主义者同盟中央委员会告同盟书", "卡·马克思和弗·恩格斯", 553, 564),
    ("德国的革命和反革命", "德国的革命和反革命", "弗·恩格斯", 565, 662),
    ("路易波拿巴的雾月十八日", "路易·波拿巴的雾月十八日", "卡·马克思", 663, 774),
    ("在人民报创刊纪念会上的演说", "在《人民报》创刊纪念会上的演说", "卡·马克思", 775, 777),
    ("中国革命和欧洲革命", "中国革命和欧洲革命", "卡·马克思", 778, 785),
    ("俄国的对华贸易", "俄国的对华贸易", "卡·马克思", 786, 789),
    ("英人在华的残暴行动", "英人在华的残暴行动", "卡·马克思", 790, 793),
    ("波斯和中国", "波斯和中国", "弗·恩格斯", 794, 800),
    ("鸦片贸易史", "鸦片贸易史", "卡·马克思", 801, 808),
    ("英中条约", "英中条约", "卡·马克思", 809, 814),
    ("中国和英国的条约", "中国和英国的条约", "卡·马克思", 815, 820),
    ("俄国在远东的成功", "俄国在远东的成功", "弗·恩格斯", 821, 825),
    ("新的对华战争", "新的对华战争", "卡·马克思", 826, 842),
    ("对华贸易", "对华贸易", "卡·马克思", 843, 847),
    ("不列颠在印度的统治", "不列颠在印度的统治", "卡·马克思", 848, 855),
    ("不列颠在印度统治的未来结果", "不列颠在印度统治的未来结果", "卡·马克思", 856, 863),
]

PUA_RE = re.compile(r'[-]')
# 单独的脚注标记段（如 ① ② ③ 独立成行）
FOOTNOTE_MARK_RE = re.compile(r'^[①-⑳㉑-㉟]+$')


def block_text(page, skip_title_area=False):
    """提取一页的正文文本块（剔除页眉、页脚页码），返回段落列表。"""
    paras = []
    for b in page.get_text("blocks"):
        x0, y0, x1, y1, text = b[0], b[1], b[2], b[3], b[4]
        if y1 < HEADER_Y:   # 页眉
            continue
        if y0 > FOOTER_Y:   # 页脚页码
            continue
        if skip_title_area and y0 < 240:   # 篇首页大标题区（作者+标题+装饰页码）
            continue
        text = PUA_RE.sub('', text)
        # 块内硬换行合并为一行（中文排版断行）
        text = re.sub(r'\s*\n\s*', '', text).strip()
        if text:
            paras.append(text)
    return paras


def extract_work(doc, start_print, end_print):
    """提取一篇著作（印刷页码闭区间）的全文。"""
    paras = []
    for i, pp in enumerate(range(start_print, end_print + 1)):
        idx = pp + 15
        paras.extend(block_text(doc[idx], skip_title_area=(i == 0)))
    return paras


def fullwidth_to_halfwidth(s):
    """仅全角数字转半角，保留全角标点。"""
    out = []
    for ch in s:
        code = ord(ch)
        if 0xFF10 <= code <= 0xFF19:   # ０-９ -> 0-9
            out.append(chr(code - 0xFEE0))
        else:
            out.append(ch)
    return ''.join(out)


def main():
    os.makedirs(OUT, exist_ok=True)
    doc = fitz.open(PDF)
    index = []
    for i, (slug, title, author, sp, ep) in enumerate(WORKS, 1):
        paras = extract_work(doc, sp, ep)
        # 过滤独立的脚注标记段
        paras = [p for p in paras if not FOOTNOTE_MARK_RE.match(p)]
        body = '\n\n'.join(paras)
        body = fullwidth_to_halfwidth(body)
        md = f"# {title}\n\n**作者：{author}**\n\n{body}\n"
        fname = f"{i:02d}-{slug}.md"
        with open(os.path.join(OUT, fname), 'w', encoding='utf-8') as f:
            f.write(md)
        index.append((i, title, author, fname, len(body)))
        print(f"[{i:02d}] {title}  ({author})  字数={len(body)}  ->  {fname}")

    # 生成目录索引（供 mkdocs nav 参考）
    with open(os.path.join(OUT, '_index.txt'), 'w', encoding='utf-8') as f:
        for i, title, author, fname, n in index:
            f.write(f"{i:02d}\t{title}\t{author}\t{fname}\t{n}\n")
    print(f"\n完成，共 {len(index)} 篇，输出到 {OUT}")


if __name__ == '__main__':
    main()
