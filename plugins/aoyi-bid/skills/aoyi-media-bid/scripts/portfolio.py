#!/usr/bin/env python3
"""核对采购人研究、作品清单、权利记录与同批文件。详见 references/portfolio.md。"""
import argparse
from datetime import date
from pathlib import Path
import re
import sys
from workbench import ERROR, digest, filled, inside, load, require, write

CATEGORIES = ('主视觉','海报','包装','品牌','文创','分镜','影片','新媒体','展陈','舞美','导视','媒介','其他')


def template(package,revision):
    return dict(package=package,revision=revision,scope='',industry='',basis='',
                research=[dict(id='F01',source='',location='',checked='',fact='',inference='',verify='')],
                research_limit='', strategy=dict(audience='',decision='',action='',evidence=['F01']),
                required=[dict(id='A01',clause='',kind='主视觉',count=1,spec='')],
                works=[dict(item='A01',file='',purpose='',rights='',credit='',review='',status='待核')],
                no_works_reason='',scenes=[])


def indexed(rows):
    require(isinstance(rows,list),'清单需为数组')
    out={}
    for row in rows:
        require(filled(row.get('id')) and row['id'] not in out,'编号缺失或重复')
        out[row['id']]=row
    return out


def filetype(p):
    # Check common file signatures. An independent viewer must inspect actual content.
    with p.open('rb') as f:
        head=f.read(2048)
    ext=p.suffix.lower()
    ok={
        '.jpg':head.startswith(b'\xff\xd8\xff'),'.jpeg':head.startswith(b'\xff\xd8\xff'),
        '.png':head.startswith(b'\x89PNG\r\n\x1a\n'),
        '.svg':bool(re.search(rb'<svg[ >\n\t]',head)),'.pdf':head.startswith(b'%PDF-'),
        '.mp4':head[4:8]==b'ftyp','.webp':head[8:12]==b'WEBP',
        '.glb':head.startswith(b'glTF'), '.psd':head.startswith(b'8BPS'),
        '.docx':head.startswith(b'PK'),'.pptx':head.startswith(b'PK')
    }
    require(ok.get(ext,False),'请提供可检查的作品或导出预览 '+p.name)


def snapshot(d,base):
    require(filled(d.get('package')) and type(d.get('revision')) is int and d['revision']>0,'缺包号或版次')
    require(all(filled(d.get(k)) for k in ['scope','industry','basis']),'缺范围、行业或依据')
    facts=indexed(d['research'])
    for key,item in facts.items():
        require(all(filled(item.get(k)) for k in ['source','location','fact','checked']),
                '研究记录缺少出处、定位、事实或核对日 '+key)
        require(date.fromisoformat(item['checked'])<=date.today(),'研究核对日不能在未来')
        if item.get('inference'):
            require(filled(item.get('verify')),'推断须有核实方法 '+key)
    require(facts or filled(d.get('research_limit')),'缺研究记录或范围限制')
    st=d['strategy']
    require(all(filled(st.get(k)) for k in ['audience','decision','action']),'未明确受众、选择与作品动作')
    refs=st['evidence']
    require(isinstance(refs,list) and (not facts or refs) and all(k in facts for k in refs),
            '策略与研究依据不对应')
    expected=indexed(d['required'])
    require(expected or filled(d.get('no_works_reason')),'缺应交作品清单或无需作品的采购依据')
    require(not expected or not d.get('no_works_reason'),'交付范围冲突')
    counts={}
    for key,v in expected.items():
        require(filled(v.get('clause')) and v.get('kind') in CATEGORIES and filled(v.get('spec'))
                and type(v.get('count')) is int and v['count']>0,'作品规格、数量或条款异常 '+key)
        counts[key]=0
    require(isinstance(d['works'],list) and isinstance(d['scenes'],list),'需作品和场景数组')
    bound={}
    seen=set()
    for v in d['works']:
        key=v.get('item')
        require(key in expected and filled(v.get('purpose')),'作品未对应交付项或未说明用途')
        p=inside(base,v['file'])
        filetype(p)
        value=digest(p)
        require(value not in seen,'同一作品重复计件 '+v['file'])
        seen.add(value)
        bound[v['file']]=value
        counts[key]+=1
    for key,item in expected.items():
        require(item['count']==counts[key],f"{key} 清单要求 {item['count']}，实交 {counts[key]}")
        require(type(item.get('spatial', False)) is bool,'spatial 必须为布尔值')
        if item.get('spatial') is True:
            require(item.get('scene') in d['scenes'],'缺重点场景复核 '+key)
    for scene in d['scenes']:
        require(scene not in bound and Path(scene).suffix.lower()=='.json','场景重复或格式有误')
        p=inside(base,scene)
        require(bool(load(p).get('sealed')),'缺已绑定的场景记录')
        bound[scene]=digest(p)
    for v in d['works']:
        item=expected[v['item']]
        if item.get('spatial') is True:
            sealed=load(inside(base,item['scene']))['sealed']
            record=sealed['views']
            require(isinstance(record,dict) and bound[v['file']] in record.values(),
                    '送审图不在对应场景的封存视图内 '+v['file'])
    return bound


def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('mode',choices=['init','seal','check'])
    a.add_argument('file',type=Path)
    a.add_argument('--package',default='')
    a.add_argument('--revision',type=int,default=1)
    arg=a.parse_args()
    p=arg.file
    require(p.suffix.lower()=='.json' and not p.is_symlink(),'请使用独立 JSON 文件')
    if arg.mode=='init':
        write(p,template(arg.package,arg.revision))
        print('已创建研究与作品模板。')
        return
    d=load(p)
    base=p.parent.resolve()
    hashes=snapshot(d,base)
    lock=p.with_suffix('.bound.json')
    # Allow review fields to be filled after binding the underlying batch.
    checks={k:v for k,v in d.items() if k!='works'}
    checks['works']=[{k:v for k,v in item.items() if k not in ('review','status')}
                     for item in d['works']]
    bundle=dict(files=hashes,scope=checks)
    if arg.mode=='seal':
        require(all(w.get('status')=='待核' and not w.get('review') for w in d['works']),
                '绑定新批次前不预填审图结论')
        write(lock,bundle)
        print('已绑定',len(d['works']),'件，逐件打开核对后再填写审查意见。')
        return
    require(lock.is_file() and not lock.is_symlink() and load(lock)==bundle,
            '尚未绑定或作品、来源和说明发生变化，须按当前版重审')
    for v in d['works']:
        require(v.get('status')=='通过' and all(filled(v.get(k)) for k in ('rights','review','credit')),
                '未核作品、来源或权利 '+v['file'])
    print('研究记录',len(d['research']),'条，作品',len(d['works']),'件，记录与文件一致。内容与权利需核实原件。')


if __name__=='__main__':
    try:
        main()
    except ERROR as exc:
        sys.exit('作品待复核。'+str(exc))
