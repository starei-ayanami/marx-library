# -*- coding: utf-8 -*-
"""为《马克思恩格斯全集》PDF 注入一级书签（篇目目录）。

原理：
1. 定位每卷 PDF 里的「目录」页，提取目录文字。
2. 解析目录，得到一级篇目的标题（含换行拼接）。
3. 用标题在 PDF 正文里定位每篇的起始页（避开目录页）。
4. 用 PyMuPDF 注入书签并设 UseOutlines。

用法：
    python add_toc_quanji.py dump   # 只导出所有卷的书签供核对，不写回 PDF
    python add_toc_quanji.py write  # 写回 PDF（覆盖 docs/downloads 下的全集文件）
"""
import os
import re
import sys
import glob

import fitz  # PyMuPDF

DOCS = os.path.join(os.path.dirname(__file__), '..', 'docs')
DOWNLOADS = os.path.join(DOCS, 'downloads')

FULL = '０１２３４５６７８９'
# 页眉/页脚/水印/点线
SKIP_EXACT = {'目  录', '目 录', '目   录', '目录', '目', '录'}
WATERMARK = '本PDF文件由S22PDF生成'


def is_page_num_line(s):
    s = s.replace(' ', '')
    if not s:
        return False
    # 去掉前导/结尾点线（点线与页码常同行出现，如「…６７７」）
    s = s.strip(' …．.')
    if not s:
        return False
    # 只含全角数字与全角破折号（页码范围）
    if all(c in FULL or c in '—－-' for c in s):
        return True
    # 罗马数字页码（如 Ⅸ—ⅩⅩⅥ）
    if all(c in 'ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩⅪⅫ—－-' for c in s):
        return True
    return False


def is_dot_line(s):
    return s.strip(' …．.') == '' and '…' in s


def is_heading(s):
    """一级篇目中需要跳过的『结构标题』（内容子条目由 x0 缩进在 parse_works 判断）。"""
    s = s.strip()
    if not s:
        return True
    sn = re.sub(r'\s+', '', s)
    # 书信卷/著作卷分册标题：卡·马克思著作 / 弗·恩格斯著作（后接年代范围）
    if re.match(r'^(?:卡·马克思|弗·恩格斯)(?:和(?:卡·马克思|弗·恩格斯))?著作$', sn):
        return True
    # 笔记一~笔记七 等子条目
    if re.match(r'^笔记[一二三四五六七八九十]+$', sn):
        return True
    # 固定子条目 / 卷末附属内容（去空格匹配，兼容「献 词」「序 言」等）
    if sn in {'献词', '序言', '序', '目录', '附录', '［附注］', '[附注]', '附注',
              '插图', '出版说明', '凡例', '注释', '人名索引',
              '期刊索引', '译后记', '生平事业年表'}:
        return True
    return False


AUTHOR_RE = re.compile(r'^(?:卡·马克思|弗·恩格斯)(?:和(?:卡·马克思|弗·恩格斯))?(?:合著|著作（[^）]*）)?。?$')
AUTHOR_PREFIX_RE = re.compile(r'^(?:卡·马克思|弗·恩格斯)(?:和(?:卡·马克思|弗·恩格斯))?。')


def is_noise(s):
    """目录中需整体丢弃的行：作者署名、编者注、页码罗马字、书信卷章节标题等。"""
    s = s.strip()
    if not s:
        return True
    if AUTHOR_RE.match(s):
        return True
    if s.startswith('用星花') or s.startswith('括号中') or s.startswith('目录第'):
        return True
    if s in ('Ⅰ', 'Ⅱ', 'Ⅲ', 'Ⅳ', 'Ⅴ'):
        return True
    if re.match(r'^[一二三四五六七八九十]+$', s):
        return True
    if s == '注' or s.endswith('编者注') or s.endswith('译者注'):
        return True
    if re.match(r'^[①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳ⒶⒷⒸⒹⒺⒻⒼⒽⒾⒿⓀⓁⓂⓃⓄⓅⓆⓇⓈⓉⓊⓋⓌⓍⓎⓏ]+$', s):
        return True
    if s.startswith('马克思恩格斯全集'):
        return True
    # 书信卷：弗·恩格斯的书信 / （日期范围） / 年份
    if s.endswith('的书信') or s.endswith('之间的书信'):
        return True
    if re.match(r'^（.*—.*）$', s):
        return True
    if re.match(r'^[０-９]+年$', s):
        return True
    # 插图说明：手稿/文稿的某一页影印件（如「…手稿的第一页」），非文章标题
    if '手稿的第一页' in s:
        return True
    return False


QUOTE_CHARS = '“”"＂\'‘’'


def _drop_key(s):
    """归一化标题用于「子条目」匹配：去空白与引号，容忍 OCR 引号差异。"""
    s = re.sub(r'\s+', '', s)
    for q in QUOTE_CHARS:
        s = s.replace(q, '')
    return s


def is_subdivision(title_text):
    """识别「大文章内部的分部/章节」——这些在目录里与主标题同级（x0 无缩进），
    但按检索需求应并入其所属大文章、只保留大文章标题。分两类：
    ① 通用：以「第X部分」开头的分部（如博士论文《德谟克利特…差别》的第一/二部分）；
    ② 特例：《德意志意识形态》《1891年社会民主党纲领草案批判》两篇的内部章节，
       它们各自占据整卷、目录未对其子目做缩进，故需按标题精确剔除。"""
    key = _drop_key(title_text)
    if re.match(r'^第[一二三四五六七八九十]+部分', key):
        return True
    return key in SUBDIVISION_TITLES


SUBDIVISION_TITLES = {
    # 《德意志意识形态》内部章节（第三卷，全卷几乎为此一篇，子目与主标题同级）
    '三、圣麦克斯',
    '新约：我',
    '１．新约的经济',
    '２．自我一致的利己主义者的现象学，或关于辩解的学说',
    '３．启示录或新智慧的逻辑',
    '４．独自性',
    '５．所有者',
    '２．辩护性评注',
    '莱比锡宗教会议闭幕',
    '第二卷对各式各样先知所代表的德国社会主义的批判',
    '真正的社会主义',
    '一、莱茵年鉴或真正的社会主义的哲学',
    '四、卡尔·格律恩。法兰西和比利时的社会运动（１８４５年达姆斯塔德版）或真正的社会主义的历史编纂学',
    '五、霍尔施坦的格奥尔格·库尔曼博士或真正的社会主义的预言',
    '真正的社会主义者',
    # 《1891年社会民主党纲领草案批判》内部章节（第二十二卷）
    '一绪论部分（十段）',
    '二政治要求',
    '三经济要求',
}


def is_range(pn):
    return ('—' in pn) or ('－' in pn) or ('-' in pn)


def normalize(s):
    return re.sub(r'\s+', '', s)


def full_to_int(s):
    return int(''.join(str(FULL.index(c)) for c in s))


def parse_page_range(pn_str):
    """从页码行解析起止印刷页码（start, end；单页时 end 为 None）。"""
    s = pn_str.replace(' ', '')
    parts = re.split(r'[—－-]', s)

    def to_int(p):
        d = ''.join(str(FULL.index(c)) for c in p if c in FULL)
        return int(d) if d else None

    start = to_int(parts[0])
    end = to_int(parts[1]) if len(parts) > 1 else None
    if end is not None and start is not None and end < start:
        # 倒序页：两数接近（如 ２９—２４）是顺序颠倒；相差悬殊（如 ７１—１８，
        # 第二数被 OCR 误读）则按首页单页处理。
        if start - end > 30:
            end = None
        else:
            start, end = end, start
    return start, end


def extract_page_number(page):
    """提取页面顶部（左右页边）的印刷页码，拼接被拆分的全角数字词。

    印刷页码位于页边（左页 x≈90、右页 x≈328），而页眉里的篇目号/日期等
    数字位于版心中部（x≈150-250）、脚注编号在更下方（y≈123+），都需排除。
    """
    digits = []
    for w in page.get_text('words'):
        x0, y0, x1, y1, txt = w[0], w[1], w[2], w[3], w[4]
        if y0 > 118:
            continue
        s = txt.strip()
        if not s or not all(c in FULL for c in s):
            continue
        if not (x0 < 130 or x0 > 280):
            continue
        digits.append((x0, s))
    if not digits:
        return None
    digits.sort()
    return full_to_int(''.join(d for _, d in digits))


def _has_toc_header(page):
    """页面顶部（y<200）是否含「目录」页眉。"""
    has_mu = has_lu = False
    for w in page.get_text('words'):
        if w[1] >= 200:
            continue
        if '目' in w[4]:
            has_mu = True
        if '录' in w[4]:
            has_lu = True
    return has_mu and has_lu


def _count_dot_lines(page):
    """统计页面上点线（……）行数，作为「目录页」的特征信号。"""
    n = 0
    for ln in page.get_text().split('\n'):
        if is_dot_line(ln):
            n += 1
    return n


def find_toc_pages(doc):
    """返回目录页的 0-based 页号列表。

    目录常跨多页，续页页眉可能是「马克思恩格斯全集」而非「目录」，
    因此以「点线行」作为目录页的可靠特征来向后扩展。
    """
    toc_start = None
    for i in range(min(40, doc.page_count)):
        if _has_toc_header(doc[i]) or _count_dot_lines(doc[i]) >= 5:
            toc_start = i
            break
    if toc_start is None:
        return []
    pages = [toc_start]
    for i in range(toc_start + 1, min(toc_start + 60, doc.page_count)):
        if _count_dot_lines(doc[i]) >= 1:
            pages.append(i)
        else:
            break
    return pages


def extract_lines(page):
    """按视觉行返回 [(x0, text)]，保持 get_text('dict') 的阅读顺序。

    缩进在 PDF 里有两种编码：①真实 x 偏移（子条目整体右移）；②前导空格 span
    （line bbox 仍贴左缘 85，但首字 x0≈101）。因此左边界 x0 取「第一个非空白
    span」的 bbox[0]，兼顾两种编码。标题/页码/点线是三条独立 dict line，
    PyMuPDF 已按阅读顺序（标题→页码→点线）返回，切勿再按 y 排序。
    """
    out = []
    d = page.get_text('dict')
    for block in d.get('blocks', []):
        if block.get('type', 0) != 0:
            continue
        for line in block.get('lines', []):
            text = ''.join(span.get('text', '') for span in line.get('spans', []))
            xs = [span['bbox'][0] for span in line.get('spans', [])
                  if span.get('text', '').strip()]
            x0 = min(xs) if xs else line['bbox'][0]
            out.append((x0, text))
    return out


def parse_works(doc, toc_pages):
    """从目录页解析一级篇目标题列表（含换行拼接），用 x0 缩进识别主标题。"""
    items = []  # (text, is_page_num, x0)
    for pi in toc_pages:
        for x0, raw in extract_lines(doc[pi]):
            stripped = raw.strip()
            if not stripped:
                continue
            if WATERMARK in stripped:
                continue
            if stripped in SKIP_EXACT:
                continue
            if is_noise(stripped):
                continue
            if is_dot_line(stripped):
                continue
            items.append((stripped, is_page_num_line(stripped), x0))

    # 主标题 x0 阈值：左边界最靠左的一簇（结构栏头/居中标题在更右侧，不影响 min）
    cand_x0 = [x0 for t, is_pn, x0 in items if not is_pn and not is_heading(t)]
    major_x0 = min(cand_x0) if cand_x0 else 80.0
    INDENT = major_x0 + 12.0

    works = []
    i = 0
    n = len(items)
    while i < n:
        text, is_pn, x0 = items[i]
        if is_pn:
            i += 1
            continue
        # 缩进行：子条目（自带页码，连同续行与页码整体跳过）
        #         或居中栏头（无页码，下一行即主标题，只跳过本行）
        if x0 >= INDENT:
            j = i + 1
            is_header = False
            while j < n and not items[j][1]:
                if items[j][2] < INDENT:
                    is_header = True
                    break
                j += 1
            i = i + 1 if is_header else j + 1
            continue
        # 结构标题（主层级）：沿用卷级标题/子条目判断
        if is_heading(text):
            j = i + 1
            while j < n and not items[j][1]:
                j += 1
            pn = items[j][0] if j < n else ''
            if is_range(pn):
                # 卷级标题（如「第一部分 博士论文和政论文章」）：只跳过本行
                i += 1
            else:
                # 子条目/子标题：连同续行与页码一起跳过
                i = j + 1
            continue
        # 篇目标题：收集到下一个页码为止
        title = [text]
        j = i + 1
        while j < n and not items[j][1]:
            title.append(items[j][0])
            j += 1
        pn = items[j][0] if j < n else ''
        start_pg, end_pg = parse_page_range(pn)
        title_text = AUTHOR_PREFIX_RE.sub('', ''.join(title), count=1)
        title_text = title_text.rstrip(' …．.')
        if is_subdivision(title_text):
            i = j + 1
            continue
        works.append((title_text, start_pg, end_pg))
        i = j + 1
    return works


def process_pdf(path, write=False):
    doc = fitz.open(path)
    toc_pages = find_toc_pages(doc)
    if not toc_pages:
        doc.close()
        return None, '未找到目录页'
    works = parse_works(doc, toc_pages)
    # 预提取正文（目录之后）：印刷页码序列 + 归一化文本
    start = toc_pages[-1] + 1
    seq = []
    texts = []
    for pi in range(start, doc.page_count):
        seq.append(extract_page_number(doc[pi]))
        texts.append(normalize(doc[pi].get_text()))
    if not write:
        doc.close()

    # 印刷页码「段」边界：页码骤降处即新一轮（正文重新编号）
    run_starts = [0]
    prev_num = None
    for i, num in enumerate(seq):
        if num is None:
            continue
        if prev_num is not None and num < prev_num:
            run_starts.append(i)
        prev_num = num

    bookmarks = []
    pos = 0
    run_idx = 0
    prev_target = -1
    prev_start = None
    prev_end = None
    for title, start_pg, end_pg in works:
        target = None
        if start_pg is not None:
            end = end_pg if end_pg is not None else start_pg
            is_single = end_pg is None
            # 范围篇目起始页不晚于上一篇起始页 → 进入新一轮（如前言后正文重新编号）
            if prev_start is not None and not is_single and start_pg <= prev_start:
                for ri in range(run_idx + 1, len(run_starts)):
                    if run_starts[ri] > pos:
                        run_idx = ri
                        pos = run_starts[ri]
                        break
            # 前向找 [start_pg, end] 内第一个印刷页码
            for k in range(pos, len(seq)):
                if seq[k] is not None and start_pg <= seq[k] <= end:
                    target = k
                    break
            # 同页多篇（连号书信共享一页）
            if target is None and is_single and start_pg == prev_start and prev_target >= 0:
                target = prev_target
        # 标题回退（页码缺失/无编号起始页）
        if target is None:
            key = normalize(title)
            if len(key) >= 2:
                for k in range(pos, len(texts)):
                    if key in texts[k]:
                        target = k
                        break
        if target is None:
            bookmarks.append((title, None))
        else:
            bookmarks.append((title, target + start + 1))
            if start_pg is not None:
                pos = target + 1
                prev_target = target
                prev_start = start_pg
                prev_end = end if end_pg is not None else start_pg
    if write:
        toc = [[1, title, page] for title, page in bookmarks if page is not None]
        doc.set_toc(toc)
        doc.set_pagemode('UseOutlines')
        tmp = path + '.tmp'
        doc.save(tmp, garbage=3, deflate=True)
        doc.close()
        os.replace(tmp, path)
    return bookmarks, works


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else 'dump'
    files = sorted(glob.glob(os.path.join(DOWNLOADS, '马克思恩格斯全集*.pdf')))
    if mode == 'write':
        total = 0
        for f in files:
            name = os.path.basename(f)
            bm, info = process_pdf(f, write=True)
            if bm is None:
                print('跳过 %s: %s' % (name, info))
                continue
            injected = sum(1 for _, pg in bm if pg is not None)
            total += injected
            print('%s: 注入 %d/%d 条书签' % (name, injected, len(bm)))
        print('共注入 %d 条书签到 %d 个文件' % (total, len(files)))
        return
    out_lines = []
    for f in files:
        name = os.path.basename(f)
        bm, info = process_pdf(f)
        if bm is None:
            out_lines.append('===== %s =====\n%s' % (name, info))
            continue
        out_lines.append('===== %s (%d 篇) =====' % (name, len(bm)))
        for t, pg in bm:
            out_lines.append('  p%-5s %s' % (pg if pg is not None else '??', t))
    open(os.path.join(os.path.dirname(__file__), '_quanji_toc_dump.txt'),
         'w', encoding='utf-8').write('\n'.join(out_lines))
    print('已导出 %d 个文件，见 tools/_quanji_toc_dump.txt' % len(files))


if __name__ == '__main__':
    main()
