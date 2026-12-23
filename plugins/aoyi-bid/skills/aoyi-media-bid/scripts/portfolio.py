#!/usr/bin/env python3
"""核对采购人研究、作品清单、权利记录与同批文件。详见 references/portfolio.md。"""
import argparse
from datetime import date
from pathlib import Path
import re
import sys
from workbench import ERROR, digest, filled, inside, load, require, write

CATEGORIES = ('主视觉','海报','包装','品牌','文创','分镜','影片','新媒体','展陈','舞美','导视','媒介','交互界面','流程图','架构图','关系图','视觉样稿','排期','其他')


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


def masters(data, base):
    """Each series binds its actual approved master, not just a filename."""
    art=indexed(data.get('art', []))
    result={}
    for key, spec in art.items():
        require(all(filled(spec.get(k)) for k in
                    ('master','version','approval','symbol','palette','typeface','layout','rights')),
                '母版缺文件、版本、依据、识别规则或权利说明 '+key)
        path=inside(base,spec['master'])
        require(path.suffix.lower() in ('.png','.jpg','.jpeg','.webp','.svg','.pdf'),
                '请提供能直接复看的母版预览 '+key)
        filetype(path)
        result[key]=digest(path)
    return art,result


def film_plan(item,work,path):
    """Check the editorial timeline in ms. Screen the playable file separately."""
    kind=item.get('film')
    film=work.get('film')
    if kind is None and film is None:
        return
    require(kind in ('board','clip') and isinstance(film,dict),'影视交付须注明分镜或样片及导演记录 '+path.name)
    if kind=='clip':
        require(path.suffix.lower()=='.mp4','样片须提交可播放的 MP4 预览 '+path.name)
    require(all(filled(film.get(k)) for k in ('choice','light','sound','production')),
            '缺导演取舍、光线、声音或制作依赖 '+path.name)
    shots=film.get('shots')
    duration=film.get('duration_ms')
    require(isinstance(shots,list) and shots and type(duration) is int and duration>0,
            '缺镜头或时长 '+path.name)
    stop=0
    for i,shot in enumerate(shots,1):
        require(all(filled(shot.get(k)) for k in ('frame','action','audio')),
                f'{path.name} 第{i}镜缺景别、动作或声音')
        end=shot.get('end_ms')
        require(type(shot.get('start_ms')) is int and shot['start_ms']==stop and
                type(end) is int and end>stop, f'{path.name} 第{i}镜时码缺失、重叠或中断')
        stop=end
    require(stop==duration,'最后一镜与片长不符 '+path.name)
    if 'exact_ms' in item:
        require(type(item['exact_ms']) is int and duration==item['exact_ms'],
                '与规定片长不符 '+path.name)


def bind_schedule(work, base, bound):
    """排期预览与可编辑原件只算一件。只核文件结构，时点与公式另验。"""
    from zipfile import BadZipFile, ZipFile

    name = work.get("schedule_source", work["file"])
    src = inside(base, name)
    parts = {".xlsx": "xl/workbook.xml", ".docx": "word/document.xml", ".pptx": "ppt/presentation.xml"}
    part = parts.get(src.suffix.lower())
    require(part, "请登记排期的可编辑底表或源件")
    try:
        with ZipFile(src) as z:
            require(part in z.namelist() and "[Content_Types].xml" in z.namelist(), "缺排期源件结构")
    except BadZipFile:
        raise ValueError("排期源件格式无效") from None
    bound[name] = digest(src)


def snapshot(d,base,*,new_seal=False):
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
    art,masters_by_id=masters(d,base)
    bound={spec['master']:masters_by_id[series] for series,spec in art.items()}
    used=set()
    seen=set()
    for v in d['works']:
        key=v.get('item')
        require(key in expected and filled(v.get('purpose')),'作品未对应交付项或未说明用途')
        p=inside(base,v['file'])
        item=expected[key]
        from visuals import CREATIVE, bind_sources
        if new_seal and item["kind"] in CREATIVE:
            require(p.suffix.lower() != ".svg" and not v.get("svg"), "重点创意画面不能用 SVG 代交")
        if item["kind"] == "排期":
            require(not item.get("render") and not v.get("svg"), "排期请用原生图表")
            bind_schedule(v, base, bound)
            if v.get("schedule_source", v["file"]) != v["file"]:
                require(p.suffix.lower() in {".png", ".jpeg", ".jpg", ".pdf", ".docx", ".pptx"}, "请登记可读的排期预览")
                filetype(p)
        else:
            filetype(p)
        if 'word_preview' in v:
            preview = inside(base,v['word_preview'])
            require(preview.suffix.lower() in {'.jpg','.jpeg','.png'}, '请登记实际 Word 入稿预览图')
            filetype(preview)
            bound[v['word_preview']] = digest(preview)
        film_plan(item,v,p)
        bind_sources(item,v,base,p,bound,filetype)
        series=item.get('series')
        visual=v.get('visual')
        if series is not None or visual is not None:
            require(filled(series) and series in art and isinstance(visual,dict),
                    '作品缺视觉母版或系列引用 '+key)
            require(visual.get('series')==series and visual.get('version')==art[series]['version']
                    and visual.get('master_sha256')==masters_by_id[series],
                    '系列、版本或母版文件不一致 '+v['file'])
            require(filled(visual.get('adapt')),'缺本载体构图与适配说明 '+v['file'])
            used.add(series)
        elif art:
            require(filled(item.get('outside_series')),'须注明本件所属系列或独立交付依据 '+key)
        if expected[key]['kind']=='交互界面':
            from interfaces import review_work
            require(p.suffix.lower() in {'.jpg','.jpeg','.png','.webp','.svg','.pdf'},
                    '界面须登记可直接检查的视觉稿或原型预览 '+key)
            review_work(v,filled)
        value=digest(p)
        require(value not in seen,'同一作品重复计件 '+v['file'])
        seen.add(value)
        bound[v['file']]=value
        counts[key]+=1
    require(used==set(art),'有母版未对应作品，核对系列编号')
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
    a.add_argument('mode',choices=['init','brief','seal','check'])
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
    if arg.mode=='brief':
        art,hashes=masters(d,base)
        require(art,'无已登记母版')
        for key,item in art.items():
            print(key,item['version'],item['master'],'master_sha256',hashes[key])
        return
    hashes=snapshot(d,base,new_seal=arg.mode=="seal")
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
    notes=set()
    for v in d['works']:
        if 'visual' in v:
            note=(v['visual']['series'],re.sub(r'\s+','',str(v.get('review',''))))
            require(note not in notes and note[1] not in ('通过','一致','已核','无误'),
                    '请按本件实际画面记录差异与核对结论 '+v['file'])
            notes.add(note)
        require(v.get('status')=='通过' and all(filled(v.get(k)) for k in ('rights','review','credit')),
                '未核作品、来源或权利 '+v['file'])
    print('研究记录',len(d['research']),'条，作品',len(d['works']),'件，记录与文件一致。内容与权利需核实原件。')


if __name__=='__main__':
    try:
        main()
    except ERROR as exc:
        sys.exit('作品待复核。'+str(exc))
