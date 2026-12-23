#!/usr/bin/env python3
"""Create a clean DOCX starting point or inspect the typography of a free-form section.
Never run init on an existing file or replace a prescribed buyer's template.
"""
import argparse
import re
from collections import defaultdict
import sys
from pathlib import Path
try:
    from docx import Document
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt, Mm, RGBColor, Twips
    from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
    from docx.enum.style import WD_STYLE_TYPE
    from docx.enum.text import WD_ALIGN_PARAGRAPH as Align
except ImportError:
    sys.exit("请使用已装 python-docx 的 Python 环境。")

# title, body, first level, second level, pagination. Select locally available families.
FONTS = ('方正公文小标宋','方正公文仿宋','方正公文黑体','方正楷体_GB2312','方正书宋_GBK')
# style, family index, pt, first line (characters), paragraph alignment, line step
SPEC = [
    ('Normal',1,16,2,Align.JUSTIFY,28.9),
    ('Title',0,22,0,Align.CENTER,34),
    ('Heading 1',2,16,2,Align.LEFT,28.9),
    ('Heading 2',3,16,2,Align.LEFT,28.9),
    ('Heading 3',1,16,2,Align.LEFT,28.9),
    ('Heading 4',1,16,2,Align.LEFT,28.9),
    ('Caption',1,16,0,Align.CENTER,28.9),
    ('Header',4,14,0,Align.LEFT,18),
    ('Footer',4,14,0,Align.LEFT,18),
    ('目录标题',0,22,0,Align.CENTER,34),
    ('目录条目',1,16,0,Align.LEFT,28.9),
    ('插图',1,16,0,Align.CENTER,28.9),
]

def setval(parent, tag, key, value):
    x = parent.find(qn('w:'+tag))
    if x is None:
        x = OxmlElement('w:'+tag)
        parent.append(x)
    x.set(qn('w:'+key), str(value))
    return x

def header_text(value):
    if value is not None and (not value.strip() or any(c in value for c in '\r\n\t')):
        raise ValueError('页眉应为采购方允许的单行短题')
    return value.strip() if value else None


def style_document(fonts=FONTS,header=None):
    header=header_text(header)
    d=Document()
    sec=d.sections[0]
    sec.page_width,sec.page_height=Mm(210),Mm(297)
    sec.top_margin,sec.bottom_margin=Mm(37),Mm(35)
    sec.left_margin,sec.right_margin=Mm(28),Mm(26)
    sec.gutter=Mm(0)
    sec.header_distance,sec.footer_distance=Mm(15),Mm(25.0)
    sec.different_first_page_header_footer=False
    d.settings.odd_and_even_pages_header_footer=True
    setval(d.settings.element,'updateFields','val','true')
    grid=setval(sec._sectPr,'docGrid','type','linesAndChars')
    grid.set(qn('w:linePitch'),'578')
    grid.set(qn('w:charSpace'),'-820')
    for name,family,size,indent,align,pitch in SPEC:
        st=d.styles[name] if name in d.styles else d.styles.add_style(name,WD_STYLE_TYPE.PARAGRAPH)
        # Remove theme properties and decorative rules inherited from Word's defaults.
        for el in st.element.xpath('w:rPr|w:pPr'):
            st.element.remove(el)
        if name!='Normal':
            st.base_style=d.styles['Normal']
            st.next_paragraph_style=d.styles['Normal']
        font=st.font
        font.name=fonts[family]
        font.size=Pt(size)
        font.color.rgb=RGBColor(0,0,0)
        font.bold=False
        font.italic=False
        rp=st.element.get_or_add_rPr()
        setval(rp,'rFonts','eastAsia',fonts[family])
        setval(rp,'rFonts','cs',fonts[family])
        setval(rp,'lang','eastAsia','zh-CN')
        pf=st.paragraph_format
        pf.alignment=align
        pf.first_line_indent=Pt(15.75*indent)
        pf.space_before=pf.space_after=Pt(0)
        pf.line_spacing=Pt(pitch)
        pf.widow_control=True
        pf.keep_together=name not in ('Normal','目录条目')
        pf.keep_with_next=name.startswith('Heading') or name in ('Title','目录标题','插图')
        pp=st.element.get_or_add_pPr()
        if name.startswith('Heading'):
            setval(pp,'outlineLvl','val',int(name[-1])-1)
        if name in ('Title','目录标题'):
            pf.space_after=Pt(28.9)
        if name=='插图':
            pf.line_spacing=1.0
        if name=='目录条目':
            from docx.enum.text import WD_TAB_ALIGNMENT, WD_TAB_LEADER
            pf.tab_stops.add_tab_stop(Mm(155),WD_TAB_ALIGNMENT.RIGHT,WD_TAB_LEADER.DOTS)
        # Use the same 22×28 pitch in engines that ignore the East Asian document grid.
        setval(pp,'snapToGrid','val',0)
        setval(pp,'autoSpaceDE','val',0)
        setval(pp,'autoSpaceDN','val',0)
        if size==16:
            setval(rp,'spacing','val',-5)
    if header:
        for head in (sec.header,sec.even_page_header):
            p=head.paragraphs[0]
            p.style='Header'
            p.alignment=Align.LEFT
            p.add_run(header)
    for even,footer in ((False,sec.footer),(True,sec.even_page_footer)):
        p=footer.paragraphs[0]
        p.style='Footer'
        p.alignment=Align.LEFT if even else Align.RIGHT
        fmt=p.paragraph_format
        if even: fmt.left_indent=Pt(14)
        else: fmt.right_indent=Pt(14)
        p.add_run('— ')
        for part in ('begin','instruction','separate','value','end'):
            r=p.add_run()
            if part=='instruction':
                x=OxmlElement('w:instrText')
                x.set(qn('xml:space'),'preserve')
                x.text=' PAGE '
                r._r.append(x)
            elif part=='value':
                r.text='2' if even else '1'
            else:
                setval(r._r,'fldChar','fldCharType',part)
        p.add_run(' —')
    d.core_properties.author=''
    d.core_properties.comments=''
    d.core_properties.last_modified_by=''
    return d


# Each template contains column labels, relative widths and the number of compact key columns.
BID_TABLES = {
    'script': (('时段', '画面与动作', '旁白与同期声', '屏幕文字'), (26, 47, 49, 34), 1),
    'shots': (('镜号', '时长', '景别与运镜', '画面与动作', '声音'), (18, 18, 36, 54, 30), 2),
    'staff': (('岗位', '主要职责', '协作交接', '交付成果'), (31, 49, 42, 34), 1),
}


def _fixed_table(doc, weights, ruled=True):
    """按当前节实际版心分配各列宽度，保留指定原表。"""
    sec = doc.sections[-1]
    usable = sec.page_width - sec.left_margin - sec.right_margin - (sec.gutter or 0)
    if usable <= 0:
        raise ValueError('请核对纸张宽度和页边距')
    total = round(usable / Twips(1))
    widths = [round(total * w / sum(weights)) for w in weights]
    widths[-1] += total - sum(widths)
    table = doc.add_table(rows=0, cols=len(weights))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    props = table._tbl.tblPr
    setval(props, 'tblW', 'type', 'dxa').set(qn('w:w'), str(total))
    borders = OxmlElement('w:tblBorders')
    props.insert_element_before(borders, 'w:tblLayout', 'w:tblLook')
    for edge in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'):
        rule = setval(borders, edge, 'val', 'single' if ruled else 'nil')
        rule.set(qn('w:sz'), '4')
        rule.set(qn('w:color'), '000000')
    margins = OxmlElement('w:tblCellMar')
    props.insert_element_before(margins, 'w:tblLook')
    for edge in ('top', 'left', 'bottom', 'right'):
        setval(margins, edge, 'type', 'dxa').set(qn('w:w'), '68')
    for column, width in zip(table.columns, widths):
        column.width = Twips(width)
    return table, widths


def add_bid_table(doc, kind, rows):
    """在当前节末尾新建一张可编辑表。rows 按 BID_TABLES 列序提供数据，不含表头。"""
    if kind not in BID_TABLES:
        raise ValueError('请选择 script、shots 或 staff')
    labels, weights, keys = BID_TABLES[kind]
    data = []
    for n, row in enumerate(rows, 1):
        if not isinstance(row, (list, tuple)) or len(row) != len(labels):
            raise ValueError(f'{kind} 第 {n} 行须按顺序提供 {len(labels)} 列')
        values = tuple('' if v is None else str(v) for v in row)
        if not any(v.strip() for v in values):
            raise ValueError(f'{kind} 第 {n} 行为空')
        data.append(values)
    if not data:
        raise ValueError('请提供表格内容')

    table, widths = _fixed_table(doc, weights)
    for i, values in enumerate([labels] + data):
        row = table.add_row()
        tr = row._tr.get_or_add_trPr()
        setval(tr, 'cantSplit', 'val', 1)
        if i == 0:
            setval(tr, 'tblHeader', 'val', 1)
        face = doc.styles['Heading 1' if i == 0 else 'Normal'].font.name or FONTS[2 if i == 0 else 1]
        for j, cell in enumerate(row.cells):
            cell.width = Twips(widths[j])
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            p = cell.paragraphs[0]
            p.alignment = Align.CENTER if i == 0 or j < keys else Align.LEFT
            pf = p.paragraph_format
            pf.first_line_indent = pf.space_before = pf.space_after = Pt(0)
            pf.keep_with_next = i == 0
            pf.line_spacing = 1.1  # Proportional line height, no fixed row height.
            setval(p._p.get_or_add_pPr(), 'snapToGrid', 'val', 0)
            run = p.add_run(values[j])
            run.font.name = face
            setval(run._r.get_or_add_rPr(), 'rFonts', 'eastAsia', face)
            run.font.size = Pt(16)
            run.font.color.rgb = RGBColor(0, 0, 0)
    return table


def _storyboard_image(source, i, sheet=False):
    """读取并核像素，嵌入时仍用原文件。"""
    import hashlib
    from io import BytesIO
    try:
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError('九宫格排版须安装 Pillow 以核对原图') from exc
    try:
        raw = source.getvalue() if isinstance(source, BytesIO) else Path(source).read_bytes()
        with Image.open(BytesIO(raw)) as img:
            if img.format not in (('PNG',) if sheet else ('PNG', 'JPEG')) or getattr(img, 'is_animated', False):
                raise ValueError('需要静态 PNG 或 JPEG')
            if img.getexif().get(274, 1) != 1:
                raise ValueError('请提供已校正方向的原图')
            pixels = img.convert('RGBA')
            if not pixels.getbbox():
                raise ValueError('图片完全透明')
            key = (img.size, hashlib.sha256(pixels.tobytes()).digest())
    except (TypeError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise ValueError(f'第 {i} 帧原图不可用，请核对图片格式、方向和内容') from exc
    return raw, pixels.size, key


def _storyboard_items(frames, sheet=False):
    """先核九帧再写入。像素去重不能取代导演对镜头连续性的判断。"""
    import math

    seen = set()
    frames = list(frames)
    if len(frames) != 9:
        raise ValueError('九宫格须有 9 个画面及对应时点，不重复占位')
    prepared = []
    last = -1
    for i, frame in enumerate(frames, 1):
        if not isinstance(frame, (tuple, list)) or len(frame) != (2 if sheet else 3):
            raise ValueError(f'第 {i} 帧须提供镜号、时间（秒），独立帧另附原图')
        shot, seconds = frame[:2]
        if type(shot) is int:
            shot = f'{shot:02d}'
        if not isinstance(shot, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.-]{0,4}', shot):
            raise ValueError(f'第 {i} 帧请用短镜号')
        if type(seconds) not in (int, float) or not math.isfinite(seconds) or seconds < 0:
            raise ValueError(f'第 {i} 帧时间须为非负秒数')
        ms = round(seconds * 1000)
        if ms <= last:
            raise ValueError(f'第 {i} 帧时码须按毫秒递增')
        last = ms
        minutes, rest = divmod(ms, 60000)
        stamp = f'{minutes:02d}:{rest//1000:02d}.{rest%1000:03d}'.rstrip('0').rstrip('.')
        if sheet:
            prepared.append((shot, stamp))
        else:
            raw, size, key = _storyboard_image(frame[2], i)
            if key in seen:
                raise ValueError(f'第 {i} 帧画面重复')
            seen.add(key)
            prepared.append((shot, stamp, raw, size))
    return prepared


def add_storyboard_grid(doc, frames):
    """在当前节追加 3×3 分镜总览，按行给出九组 (镜号, 秒数, PNG/JPEG 路径或 BytesIO)。
    同一镜号可对应不同时点。可在调用前加独立标题并设置段前分页。
    """
    return _storyboard_table(doc, _storyboard_items(frames))


def add_storyboard_sheet(doc, labels, image):
    """对单张已确认等分的 3×3 PNG 开九个分镜视窗。labels 为九组 (镜号, 秒数)。
    仅供概念总览，不可将一张图登记成九张独立原图。
    """
    labels = _storyboard_items(labels, sheet=True)
    raw, size, _ = _storyboard_image(image, 1, sheet=True)
    if min(size) < 3:
        raise ValueError('原图过小，不能分为九格')
    items = [(shot, stamp, raw, size) for shot, stamp in labels]
    return _storyboard_table(doc, items, sheet=True)


def _storyboard_table(doc, items, sheet=False):
    from io import BytesIO

    sec = doc.sections[-1]
    width = sec.page_width - sec.left_margin - sec.right_margin - (sec.gutter or 0)
    height = sec.page_height - sec.top_margin - sec.bottom_margin
    # 每行留给镜号、时码和内边距，页首留独立标题和一行导语。
    # 预留文字网格和表格内距，兼容导出时首列额外的字距。
    max_width = width // 3 - Mm(9)
    max_height = (height - Mm(72)) // 3
    if min(max_width, max_height) <= 0:
        raise ValueError('请核对九宫格所在节的版心')
    table, widths = _fixed_table(doc, (1, 1, 1), ruled=False)
    for i in range(3):
        row = table.add_row()
        setval(row._tr.get_or_add_trPr(), 'cantSplit', 'val', 1)
        for j, cell in enumerate(row.cells):
            shot, stamp, raw, (w, h) = items[i * 3 + j]
            cell.width = Twips(widths[j])
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            image, caption = cell.paragraphs[0], cell.add_paragraph()
            for p in (image, caption):
                p.alignment = Align.CENTER
                pf = p.paragraph_format
                pf.first_line_indent = pf.space_before = pf.space_after = Pt(0)
                pf.line_spacing = 1.0
                pf.keep_together = True
                pf.keep_with_next = p is image or i < 2
                setval(p._p.get_or_add_pPr(), 'snapToGrid', 'val', 0)
            scale = min(max_width / w, max_height / h)
            picture = image.add_run().add_picture(BytesIO(raw), width=round(w * scale), height=round(h * scale))
            if sheet:
                # DrawingML 用千分之一百分点，四边各向内收 0.15%，剔除拼缝。
                cut = (150, 33483, 66817)
                rect = OxmlElement('a:srcRect')
                for side, inset in zip('ltrb', (cut[j], cut[i], cut[2 - j], cut[2 - i])):
                    rect.set(side, str(inset))
                fill = picture._inline.xpath('.//pic:blipFill')[0]
                fill.insert(fill.index(fill.find(qn('a:blip'))) + 1, rect)
            for value in (shot, ' ', stamp):
                r = caption.add_run(value)
                r.font.size = Pt(16)
                r.font.color.rgb = RGBColor(0, 0, 0)
    return table


def field_codes(p):
    # Word may split the instruction across several runs. PAGE is not PAGEREF.
    stack=[]
    for el in p.iter():
        if el.tag==qn('w:fldSimple'):
            yield el.get(qn('w:instr'),'').strip()
        elif el.tag==qn('w:fldChar'):
            t=el.get(qn('w:fldCharType'))
            if t=='begin': stack.append([])
            elif t=='end' and stack: yield ''.join(stack.pop()).strip()
        elif el.tag==qn('w:instrText'):
            if stack: stack[-1].append(el.text or '')
            else: yield (el.text or '').strip()


PAGE_LINE=re.compile(r'(?:[—–－-]{1,2}\d+[—–－-]{1,2}|第\d+页(?:[,，/、]?共\d+页)?|[Pp]age\d+(?:of\d+)?)')


def check_running_text(d,errors,header):
    """Catch running labels in main-story paragraphs, including manual breaks."""
    edges=defaultdict(set)
    seen=defaultdict(list)
    previous=None
    start=True
    labels={'Header','Footer','页眉','页脚'}
    styles={st.style_id for st in d.styles if st.name in labels} | labels
    for i,p in enumerate(d.element.body.xpath('.//w:p'),1):
        if any(re.match(r'^(?:PAGE|NUMPAGES|SECTIONPAGES)\b',c,re.I) for c in field_codes(p)):
            errors.append(f'正文第{i}段误放页码域，应放入页脚')
        style=p.xpath('./w:pPr/w:pStyle/@w:val')
        style=style[0] if style else ''
        if style in styles and p.xpath('.//w:t'):
            errors.append(f'正文第{i}段误用页眉或页脚样式')
        # Repeated headings and table rows are ordinary content, not running heads.
        if p.xpath('ancestor::w:tbl|ancestor::w:txbxContent'):
            previous=None
            start=False
            continue
        if p.xpath('./w:pPr/w:pageBreakBefore[not(@w:val="0" or @w:val="false" or @w:val="off")]'):
            start=True
        if style not in ('','Normal','正文'):
            previous=None
            start=bool(p.xpath('./w:pPr/w:sectPr'))
            continue
        parts=['']
        for node in p.xpath('.//w:t|.//w:br|.//w:cr|.//w:lastRenderedPageBreak'):
            if node.tag==qn('w:t'):
                parts[-1]+=node.text or ''
            else:
                is_page=node.tag==qn('w:lastRenderedPageBreak') or node.get(qn('w:type'))=='page'
                parts.extend([None if is_page else '', ''])
        if p.xpath('./w:pPr/w:sectPr'): parts.append(None)
        for chunk in parts:
            if chunk is None:
                if previous: edges[previous[0]].add(previous[1])
                previous=None
                start=True
                continue
            text=''.join(chunk.split())
            if not text: continue
            if PAGE_LINE.fullmatch(text):
                errors.append(f'正文第{i}段疑似手写页码，核对后改用页脚 PAGE 域')
            if header and text==''.join(header.split()):
                errors.append(f'正文第{i}段重复指定页眉')
            previous=None
            if 2<=len(text)<=40 and not re.search(r'[。！？；：]|^[一二三四五六七八九十]+、|^（[一二三四五六七八九十0-9]+）',text):
                previous=(text,i)
                seen[text].append(i)
                if start: edges[text].add(i)
            start=False
    if previous: edges[previous[0]].add(previous[1])
    for text,locations in seen.items():
        if len(edges[text])>=2 or (len(locations)>=3 and re.search('标书|投标|标段|技术标|商务标|响应文件|项目编号|采购编号|项目名称|有限公司',text)):
            where='、'.join(map(str,locations[:4]))
            errors.append('正文第'+where+'段疑似重复页眉或页脚，核对页边短行，不要逐页粘贴')


def inspect(path,fonts=FONTS,header=None):
    header=header_text(header)
    d=Document(path)
    errors=[]
    def require(cond,msg):
        if not cond: errors.append(msg)
    def near(val,goal,tol=0.12):
        return val is not None and abs(val-goal)<=tol
    for n,sec in enumerate(d.sections,1):
        for key,val in dict(page_width=210,page_height=297,top_margin=37,bottom_margin=35,left_margin=28,right_margin=26).items():
            size=getattr(sec,key)
            require(size is not None and near(size.mm,val),f'节{n} {key} 应为 {val} mm')
        require(not sec.different_first_page_header_footer,f'节{n} 首页另设页眉页脚，须按指定原件另核')
        for even,head,f in ((False,sec.header,sec.footer),(True,sec.even_page_header,sec.even_page_footer)):
            mark='偶' if even else '奇'
            label=f'节{n} {mark}数页'
            element=head._element
            paras=head.paragraphs
            if header:
                require(len(paras)==1 and paras[0].text==header and paras[0].style.name=='Header'
                        and paras[0].alignment==Align.LEFT,label+'真实页眉与指定短题或位置不符')
            else:
                require(not element.xpath('.//w:t'),label+'有未指定的页眉')
            require(not element.xpath('.//w:drawing|.//w:pBdr|.//w:tbl|.//w:fldChar|.//w:fldSimple'),
                    label+'页眉含装饰线、图表或字段')
            rows=f.paragraphs
            if len(rows)!=1 or f.tables:
                errors.append(label+'页脚缺失或有额外内容')
                continue
            p=rows[0]
            fmt=p.paragraph_format
            inset=fmt.left_indent if even else fmt.right_indent
            require(p.style.name=='Footer' and p.alignment==(Align.LEFT if even else Align.RIGHT)
                    and inset is not None and near(inset.pt,14),label+'码位置')
            codes=list(field_codes(p._p))
            cached=''.join(t.text or '' for t in p._p.xpath('.//w:t'))
            require(len(codes)==1 and re.match(r'^PAGE\b',codes[0],re.I)
                    and re.fullmatch(r'—\s*[0-9]*\s*—',cached)
                    and not p._p.xpath('.//w:drawing|.//w:pict'),label+'码字段缺失、重复或含额外内容')
    check_running_text(d,errors,header)
    require(d.settings.odd_and_even_pages_header_footer,'未启用奇偶页')
    spec={s[0]:s for s in SPEC}
    for name,family,size,indent,align,pitch in SPEC:
        if name=='Header' and not header: continue
        if name not in d.styles:
            errors.append('缺样式 '+name)
            continue
        st=d.styles[name]
        fam=st.element.xpath('./w:rPr/w:rFonts')
        require(fam and fam[0].get(qn('w:eastAsia'))==fonts[family],name+' 中文字体不符')
        require(st.font.size is not None and near(st.font.size.pt,size),name+' 字号不符')
        require(str(st.font.color.rgb)=='000000',name+' 样式颜色不符')
        if name=='Normal':
            f=st.paragraph_format
            require(f.first_line_indent is not None and near(f.first_line_indent.pt,31.5),'正文首行缩进不符')
            require(hasattr(f.line_spacing,'pt') and near(f.line_spacing.pt,pitch),'正文行距不符')
        if name=='Title': require(st.paragraph_format.alignment==Align.CENTER,'标题未居中')
    paragraphs=0
    for i,p in enumerate(d.paragraphs,1):
        name=p.style.name
        if not p.text.strip(): continue
        if name not in spec:
            errors.append(f'段{i} 非预设样式，需复核 {name}')
            continue
        _,family,size,_,_,pitch=spec[name]
        if name=='Normal':
            paragraphs+=1
            pf=p.paragraph_format
            if pf.first_line_indent is not None:
                require(near(pf.first_line_indent.pt,31.5),f'段{i} 手改缩进')
            if pf.line_spacing is not None:
                require(hasattr(pf.line_spacing,'pt') and near(pf.line_spacing.pt,pitch),f'段{i} 手改行距')
            require(not p.text.startswith(('　','  ','\t')),f'段{i} 疑似用空格重复缩进')
        for run in p.runs:
            if not run.text.strip(): continue
            f=run.font
            require(f.size is None or near(f.size.pt,size),f'段{i} 手改字号')
            require(f.color.rgb is None or str(f.color.rgb)=='000000',f'段{i} 彩色正文')
            for r in run._r.xpath('w:rPr/w:rFonts'):
                require(r.get(qn('w:eastAsia'),fonts[family])==fonts[family],f'段{i} 手改中文字体')
    # Also inspect table cells, text boxes, fields and hyperlinks missed by d.paragraphs.
    style_sizes={st.get(qn('w:styleId')):st.xpath('./w:rPr/w:sz/@w:val')
                 for st in d.styles.element.xpath('./w:style')}
    for i,para in enumerate(d.element.body.xpath('.//w:p'),1):
        if not para.xpath('.//w:t'):continue
        for run in para.xpath('./w:r|./w:hyperlink/w:r|./w:fldSimple/w:r'):
            if not any((t.text or '').strip() for t in run.xpath('./w:t')):continue
            sizes=run.xpath('./w:rPr/w:sz/@w:val')
            if not sizes:
                style_ids=run.xpath('./w:rPr/w:rStyle/@w:val') or para.xpath('./w:pPr/w:pStyle/@w:val')
                if style_ids:
                    sizes=style_sizes.get(style_ids[0],[])
            if sizes and float(sizes[0])<32:
                errors.append(f'正文或表内第{i}段出现小于三号的字，移入正文或核对指定原表')
                break
    require(paragraphs>0,'未检测到实写正文')
    return list(dict.fromkeys(errors))

def parts_errors(d,parts):
    """Check the free-form delivery envelope, not a buyer's prescribed table of contents."""
    expected={'both':['技术标','商务标'],'technical':['技术标'],'business':['商务标']}[parts]
    found=[]
    issues=[]
    current=None
    has_content=False
    for p in d.element.body:
        if p.tag==qn('w:tbl'):
            if current and p.xpath('.//w:t'): has_content=True
            continue
        if p.tag!=qn('w:p'): continue
        style=p.xpath('w:pPr/w:pStyle/@w:val')
        tag=style[0] if style else 'Normal'
        text=''.join(''.join(x.text or '' for x in p.xpath('.//w:t')).split())
        if not text: continue
        level=re.fullmatch(r'(?:Heading|标题)([1-9])',tag)
        if not (level or tag in ('Title','标题')):
            if re.fullmatch(r'第[一二三四五六七八九十0-9]+部分.{1,25}',text):
                issues.append('分部标题须使用 Title 样式 '+text)
            if current and tag in ('Normal','正文'): has_content=True
            continue
        title=re.sub(r'^(?:第[一二三四五六七八九十0-9]+(?:部分|篇|卷|章)|[一二三四五六七八九十0-9]+[、.．])[:：、.．]?', '', text)
        if re.match(r'^(?:内部审查记录|派工单|编标说明|评分自评|投前研判|投标复盘|待补资料清单|取材清单|模拟评审意见)$',title):
            issues.append('内部工作标题不得入册 '+title)
        if not level:
            name=next((v for v in ('技术标','商务标') if title.endswith(v)),None)
            if not name:
                if current or title in ('资格标','报价标','经济标','复盘','自评','工作说明') or re.match(r'第.+部分',text):
                    issues.append('两部分以外的总标题 '+text)
                continue
            if current and not has_content: issues.append(current+'缺实写内容')
            found.append(name)
            current=name
            has_content=False
        elif re.match(r'^第[一二三四五六七八九十0-9]+部分',text):
            issues.append('核对分部层级，标别用 Title 样式 '+text)
        elif title in ('技术标','商务标') and level:
            issues.append('标别层级不符 '+text)
    if current and not has_content: issues.append(current+'缺实写内容')
    if sorted(found)!=sorted(expected):
        issues.append('交付范围应为'+'、'.join(expected)+'，实际识别为'+('、'.join(found) or '未找到标别'))
    return issues


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=('init','check'))
    parser.add_argument('path',type=Path)
    parser.add_argument('--fonts',nargs=5,default=FONTS,metavar=('TITLE','BODY','HEI','KAI','SONG'))
    parser.add_argument('--header',help='仅按采购要求在真实奇偶页眉左侧放置指定短题，默认不设')
    parser.add_argument('--parts',choices=('both','technical','business'),help='检查自由编排的两部分合册或对应分册')
    args=parser.parse_args()
    if args.parts and args.action!='check': parser.error('--parts 只用于 check')
    if args.path.suffix.lower()!='.docx': parser.error('仅处理 .docx')
    if args.action=='init':
        d=style_document(args.fonts,args.header)
        with args.path.open('xb') as out: d.save(out)
        print('已建立公文样式空稿。须实写、渲染、检查字体与逐页复核。')
        return 0
    problems=inspect(args.path,args.fonts,args.header)
    if args.parts: problems.extend(parts_errors(Document(args.path), args.parts))
    print('DOCX 结构检查',len(problems),'处待处理。另核 PDF 字体、行字数、页码距离、表图和有效内容。')
    for msg in problems[:24]:print(msg)
    return int(bool(problems))

if __name__=='__main__':
    try:
        sys.exit(main())
    except (OSError,ValueError,KeyError) as exc:
        sys.exit('未完成。'+str(exc))
