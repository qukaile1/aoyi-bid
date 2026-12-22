#!/usr/bin/env python3
"""Inspect a rendered, continuously numbered, freely formatted A4 PDF. Read only."""
import argparse
import re
import sys
from collections import Counter
from pathlib import Path

def audit(path,start=1,header=None):
    if header is not None and (not header.strip() or any(c in header for c in '\r\n\t')):
        raise ValueError('页眉应为采购方允许的单行短题')
    title=''.join((header or '').split())
    edge_lines={}
    from pypdf import PdfReader
    doc=PdfReader(str(path))
    mm=72/25.4
    problems=[]
    fonts=Counter()
    line_max=0
    full_lines=0
    if not doc.pages:
        raise ValueError('空 PDF')
    for no,page in enumerate(doc.pages,1):
        box=page.cropbox
        w,h=float(box.width),float(box.height)
        where=f'PDF 第{no}页'
        if page.rotation or abs(w-210*mm)>mm or abs(h-297*mm)>mm:
            problems.append(where+' 尺寸、方向或裁剪框不符，检查采购原表例外')
            continue
        num=no+start-1
        head=[]
        footer=[]
        body=[]
        def visit(text,cm,tm,font,size):
            if not text.strip():return
            x=tm[4]*cm[0]+tm[5]*cm[2]+cm[4]-float(box.left)
            y=tm[4]*cm[1]+tm[5]*cm[3]+cm[5]-float(box.bottom)
            name=re.sub(r'^/?(?:[A-Z]{6}\+)?','',str((font or {}).get('/BaseFont','?')))
            fonts[(name,round(size,1))]+=len(text.strip())
            if 9*mm<=y<34*mm:
                footer.append((x,y,text.strip(),size))
            elif y>h-36*mm:
                head.append((x,y,text.strip(),size))
            elif 34*mm<=y<=h-36*mm:
                body.append((y,x,text.strip(),size))
        page.extract_text(visitor_text=visit)
        head.sort()
        running=''.join(''.join(t[2].split()) for t in head)
        if running!=title:
            problems.append(where+' 页眉与指定短题不符' if title else where+' 上白边内有文字，核对页眉及版心')
        elif head:
            if abs(head[0][0]/mm-28)>2 or any(abs(t[3]-14)>.2 for t in head):
                problems.append(where+' 页眉未对齐左侧版心或字号不符')
        # Physical page edges catch automatic page wraps not stored in the DOCX.
        if body:
            for side,edge in (('首',max(t[0] for t in body)),('尾',min(t[0] for t in body))):
                runs=sorted((x,txt) for y,x,txt,size in body if abs(y-edge)<2)
                text=''.join(''.join(txt.split()) for x,txt in runs)
                if not text: continue
                if text==title or re.fullmatch(r'[—–－-]{1,2}\d+[—–－-]{1,2}|第\d+页(?:[,，/、]?共\d+页)?',text):
                    problems.append(where+' 版心'+side+'行疑似误放页眉或页码')
                elif len(text)<=40 and re.search('标书|投标文件|标段|技术标|商务标|响应文件|项目编号|采购编号|项目名称|有限公司',text):
                    edge_lines.setdefault((side,text),[]).append(no)
        footer.sort()
        value=''.join(re.sub(r'\s+','',s[2]) for s in footer)
        if value!=f'—{num}—':
            problems.append(where+' 页码、次序或一字线需复核')
        elif footer:
            x,y,_,_=footer[0]
            if (num%2==1 and x<w/2) or (num%2==0 and x>w/2):
                problems.append(where+' 页码内外侧错误')
            if abs(y/mm-26.4)>1.6 or any(abs(t[3]-14)>.2 for t in footer):
                problems.append(where+' 页码字号或位置需核对')
        small=sorted({round(t[3],1) for t in body if 0<t[3]<15.8})
        if small:
            problems.append(where+' 版心内疑似辅助小字（磅）'+str(small)+'，核对源稿、嵌图及采购指定格式')
        rows=[]
        for y,x,txt,size in sorted(body,reverse=True):
            if abs(size-16)>.2:continue
            if not rows or abs(y-rows[-1][0])>2:
                rows.append([y,[]])
            rows[-1][1].append((x,txt))
        pure=[''.join(t for x,t in sorted(parts)) for y,parts in rows]
        pure=[s for s in pure if re.fullmatch('[一-鿿]+',s)]
        full_lines+=sum(len(s)==28 for s in pure)
        line_max=max(line_max,len(rows))
        if len(rows)>22 or any(len(s)>28 for s in pure):
            problems.append(where+' 疑似行数或字数超出常规版面，核对图文及换行')
    for (side,text),nums in edge_lines.items():
        if len(nums)>1:
            problems.append('PDF 第'+'、'.join(map(str,nums[:5]))+'页版心'+side+'行疑似重复短题，核对正文与跨页表头')
    print(f'实读 {len(doc.pages)} 个物理页。三号字最多每面 {line_max} 行，检测到 {full_lines} 行连续28个汉字。')
    print('实际字体、字号、字符数（按出现频次）')
    for (name,pt),chars in fonts.most_common(20):
        print(f'  {name}　{pt:g} 磅　{chars} 字符')
    print('核实字体有无替换。单独检查插图和原表。物理页数不得直接当作有效页数。')
    return list(dict.fromkeys(problems))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('file',type=Path)
    p.add_argument('--start',type=int,default=1,help='本文件第一面的可见页码')
    p.add_argument('--header',help='仅核对采购人指定的真实左侧页眉短题')
    args=p.parse_args()
    if args.start<1:p.error('首页页码必须是正整数')
    try:
        problems=audit(args.file,args.start,args.header)
    except ImportError:
        sys.exit('需使用已装 pypdf 的 Python 环境')
    except Exception as exc:
        sys.exit('检查中止。'+str(exc))
    for item in problems[:30]:print(item)
    print('版面疑点',len(problems),'处。仍需逐页目检。')
    return int(bool(problems))
if __name__=='__main__':
    sys.exit(main())
