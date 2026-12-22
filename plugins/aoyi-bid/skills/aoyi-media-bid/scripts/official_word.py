#!/usr/bin/env python3
"""Create a clean DOCX starting point or inspect the typography of a free-form section.
Never run init on an existing file or replace a prescribed buyer's template.
"""
import argparse
import sys
from pathlib import Path
try:
    from docx import Document
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt, Mm, RGBColor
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

def style_document(fonts=FONTS):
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

def inspect(path,fonts=FONTS):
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
        for head in [sec.header,sec.even_page_header,sec.first_page_header]:
            require(not head._element.xpath('.//w:t|.//w:drawing|.//w:pBdr'),f'节{n} 有页眉或装饰线')
        for even,f in ((False,sec.footer),(True,sec.even_page_footer)):
            p=f.paragraphs[0]
            fmt=p.paragraph_format
            inset=fmt.left_indent if even else fmt.right_indent
            mark='偶' if even else '奇'
            require(p.style.name=='Footer' and p.alignment==(Align.LEFT if even else Align.RIGHT)
                    and inset is not None and near(inset.pt,14),f'节{n} {mark}数页码位置')
            require(p.text.count('—')==2 and any(x.text and x.text.strip()=='PAGE'
                for x in p._p.xpath('.//w:instrText')),f'节{n} {mark}数页码字段缺失')
    require(d.settings.odd_and_even_pages_header_footer,'未启用奇偶页')
    spec={s[0]:s for s in SPEC}
    for name,family,size,indent,align,pitch in SPEC:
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

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=('init','check'))
    parser.add_argument('path',type=Path)
    parser.add_argument('--fonts',nargs=5,default=FONTS,metavar=('TITLE','BODY','HEI','KAI','SONG'))
    args=parser.parse_args()
    if args.path.suffix.lower()!='.docx': parser.error('仅处理 .docx')
    if args.action=='init':
        d=style_document(args.fonts)
        with args.path.open('xb') as out: d.save(out)
        print('已建立公文样式空稿。须实写、渲染、检查字体与逐页复核。')
        return 0
    problems=inspect(args.path,args.fonts)
    print('DOCX 结构检查',len(problems),'处待处理。另核 PDF 字体、行字数、页码距离、表图和有效内容。')
    for msg in problems[:24]:print(msg)
    return int(bool(problems))

if __name__=='__main__':
    try:
        sys.exit(main())
    except (OSError,ValueError,KeyError) as exc:
        sys.exit('未完成。'+str(exc))
