#!/usr/bin/env python3
"""按包管理本地工作区。只执行技能自身的检查程序，不执行输入清单中的命令。"""
import argparse
import csv
from decimal import Decimal, InvalidOperation
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGES = ('intake', 'research', 'art', 'plan', 'draft', 'bulk', 'business', 'review', 'assembly')
MODULES = ('portfolio', 'manuscript', 'commercial', 'panel')
ALIASES = {'标包标识':'package', '项目编号':'project', '包号':'lot', '投标主体':'bidder',
           '来源':'source', '截止时间':'due', '负责人':'owner', '行业':'sector', '线索编号':'lead_id'}
ERROR = (ValueError, OSError, TypeError, KeyError, AttributeError, IndexError, csv.Error, InvalidOperation, OverflowError)


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def filled(s):
    return isinstance(s, str) and s.strip() not in ('', '-', '待核', '未知', '待填')


def inside(base, name, file=True):
    require(filled(name) and not Path(name).is_absolute() and '..' not in Path(name).parts,
            '须使用包内相对路径')
    p = base / name
    require(p.resolve() == p.absolute() and base in p.resolve().parents, '路径越界或包含链接')
    if file:
        require(p.is_file() and p.stat().st_size, '文件缺失或为空 '+name)
    return p


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def write(path, obj):
    text = json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False)+'\n'
    with path.open('x', encoding='utf-8') as f:
        f.write(text)


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1048576), b''):
            h.update(block)
    return h.hexdigest()


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def instant(text):
    t = datetime.fromisoformat(text.replace('Z', '+00:00'))
    require(t.tzinfo is not None, '时间需注明时区')
    return t


def validate(rows):
    require(isinstance(rows, list) and rows, '至少需要一条线索')
    seen, lots = set(), set()
    for row in rows:
        key = row['package']
        require(isinstance(key, str) and re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}', key)
                and key.lower() not in seen and not re.fullmatch(r'(?i:con|prn|aux|nul|com[1-9]|lpt[1-9])',key),
                '标包标识非法或重复 '+str(key))
        require(all(filled(row.get(k)) for k in ('project','lot','source')), '缺项目、包号或来源 '+key)
        entity = tuple(str(row.get(k) or '').strip().casefold() for k in ('project','lot','bidder'))
        require(entity not in lots, '项目、包号与投标主体重复 '+key)
        seen.add(key.lower())
        lots.add(entity)
        if row.get('due'):
            instant(row['due'])
        items = row.get('reservations', [])
        require(isinstance(items,list), '排期必须为列表')
        for item in items:
            require(filled(item.get('resource')) and instant(item['start']) < instant(item['end']),
                    '资源或起止时间异常 '+key)
    return rows


def read_queue(path):
    if path.suffix.lower() == '.csv':
        with path.open(encoding='utf-8-sig', newline='') as f:
            raw = csv.DictReader(f)
            cols = [ALIASES.get(k,k) for k in raw.fieldnames or []]
            require(len(cols)==len(set(cols)), '存在重复列')
            rows = [{ALIASES.get(k,k):v.strip() for k,v in row.items()
                     if ALIASES.get(k,k) in ALIASES.values() and v} for row in raw]
    else:
        rows = load(path)
        require(isinstance(rows,list), 'JSON 线索格式应为数组')
        rows = [{k:v for k,v in row.items() if k in ALIASES.values() or k=='reservations'}
                for row in rows]
    return validate(rows)


def conflicts(rows):
    used = {}
    for row in rows:
        for item in row.get('reservations', []):
            who = item['resource'].strip().casefold()
            start, end = instant(item['start']), instant(item['end'])
            for a,b,key in used.setdefault(who,[]):
                if key != row['package'] and max(start,a)<min(end,b):
                    yield f"排期重叠，需复核 {key} / {row['package']} · {who}"
            used[who].append((start,end,row['package']))


def revision(base):
    versions = sorted(p for p in base.iterdir() if re.fullmatch('R[0-9]{4}',p.name))
    require(bool(versions), '未找到版次')
    folder = inside(base,versions[-1].name,False)
    return folder,int(folder.name[1:])


def make_revision(base, row, number, reason, mode="B"):
    require(number<=9999 and filled(reason), '须给出新版本依据或核对版本号')
    work = base/f'R{number:04d}'
    work.mkdir()
    (work/'records').mkdir()
    write(work/'job.json',dict(package=row['package'], revision=number, intake=row, reason=reason,
                               created=stamp(),mode=mode,communication_check=True,delivery_check=True,output_check=True,capability_check=True))
    print(row['package'],work.name,'协同模式',mode,reason)


def same(data, key, num):
    require(data.get('package')==key and type(data.get('revision')) is int
            and data['revision']==num, '包号或版本不一致')


def context(work, row, num):
    data = load(inside(work,'job.json'))
    same(data,row['package'],num)
    require(data['intake']==row, '初始线索已改变，应根据更正另开版次')


def records(work):
    path = inside(work,'records',False)
    require(path.is_dir(), '记录目录异常')
    return sorted(p for p in path.glob('*.json') if re.fullmatch('[0-9]{6}.json',p.name))


def latest(work):
    steps = records(work)
    if not steps:
        return '待解析 · '+load(inside(work,'job.json'))['reason'],False
    current = {}
    for path in steps:
        obj = load(inside(work,'records/'+path.name))
        for file,value in obj['files'].items():
            current[file]=(value,obj['stage'])
    stale=[]
    for name,(value,stage) in current.items():
        try:
            ok = digest(inside(work,name))==value
        except ERROR:
            ok = False
        if not ok:
            stale.append(stage+' '+name)
    if stale:
        return '文件变更，需复核 '+'、'.join(stale),True
    return obj['stage']+' · '+obj['by']+' · 下一步 '+obj['next'],False


def record(work,a):
    from decisions import Log
    log=Log(work)
    log.guard(a.stage)
    if STAGES.index(a.stage)>=STAGES.index('plan') and (log.job.get('capability_check') or (work/'capabilities.json').exists()):
        from capabilities import gate
        gate(work,a.stage,log)
    require(filled(a.by) and filled(a.next), '须注明责任岗位和下一步')
    files = {}
    for name in a.files:
        p=inside(work,name)
        require(p.relative_to(work).parts[0] not in ('records','decisions','job.json'), '请记录实际产物')
        files[p.relative_to(work).as_posix()]=digest(p)
    paths=records(work)
    number=int(paths[-1].stem)+1 if paths else 1
    require(number<=999999, '记录数已达到上限')
    write(work/'records'/f'{number:06d}.json',
          dict(stage=a.stage, by=a.by, next=a.next, files=files, at=stamp()))
    print('已记续写位置',work.parent.name,work.name,number)


def call(tool,*args,cache=None):
    entry=[str(HERE/(tool+'.py'))] if cache is None else [str(HERE/'pages.py'),tool]
    cmd=[sys.executable,'-B',*entry,*map(str,args)]
    result=subprocess.run(cmd,input=json.dumps(str(cache)) if cache is not None else None,
                          env=dict(os.environ,PYTHONIOENCODING='utf-8'),
                          capture_output=True,encoding='utf-8',errors='replace')
    print((result.stdout+result.stderr).strip())
    return result.returncode==0


def prior(work,key,num):
    """Find the most recent panel, even if an intervening revision stopped before review."""
    from panel import carried
    for i in range(num-1,0,-1):
        path=inside(work.parent,f'R{i:04d}/panel.json',False)
        if path.is_file():
            old=load(path)
            same(old,key,i)
            if old.get('sealed'):
                return path,carried(old)
    return None,{}


def compare_prior(work,key,num,review):
    path,issues=prior(work,key,num)
    if path is not None:
        require(review.get('previous')==digest(path) and review.get('carry')==issues,
                '未正确继承上一版返工项，先复核旧票并执行 panel.py revise')


def audit(work,row,num,draft):
    with tempfile.TemporaryDirectory(prefix='aoyi-audit-') as cache:
        return _audit(work,row,num,draft,Path(cache).resolve())


def _audit(work,row,num,draft,cache):
    key=row['package']
    issues=[]
    from decisions import Log
    try:
        # Read-only diagnostics still run. Do not label a pending lot as cleared.
        log=Log(work)
        log.guard('review' if draft else 'final',diagnostic=True)
        if not draft:
            log.bound_final()
    except ERROR as e:
        issues.append('协同暂停 '+str(e))
    try:
        from capabilities import gate
        gate(work, 'review' if draft else 'assembly')
    except ERROR as exc:
        issues.append('适用范围、阶段实物或原件变化 '+str(exc))
    data={}
    for name in MODULES:
        try:
            p=inside(work,name+'.json')
            item=load(p)
            same(item,key,num)
            if name=='panel':
                compare_prior(work,key,num,item)
                if not draft and item.get('simulation'):
                    issues.append('演练票不得用于整包验收')
            data[name]=item
            if not call(name,'check',p,cache=cache if name=='manuscript' else None):
                issues.append(name)
        except ERROR as e:
            issues.append(name+' '+str(e))
    trace_required=load(inside(work,'job.json')).get('communication_check') or any(
            (work/name).exists() for name in ('signal.json','trace.json'))
    if load(inside(work,'job.json')).get('output_check') and not trace_required:
        issues.append('缺图表、创意与排期入稿核对所需的派工和追溯')
    if trace_required:
        try:
            args=['check',inside(work,'signal.json'),inside(work,'trace.json'),
                  '--manuscript',inside(work,'manuscript.json')]
            if not draft:
                args.extend(['--volume',inside(work,'volume.json')])
            if not call('propagation',*args,cache=cache):
                issues.append('逐项取材与正文追溯')
            else:
                from interfaces import match_portfolio
                plan=load(args[1])
                match_portfolio(plan, data.get('portfolio',{}))
                if plan.get('output_rules') != 1:
                    issues.append('旧版派工未核图表、创意和排期实物，请按本版重建本包派工及追溯')
                elif draft:
                    from deliverables import check as check_outputs
                    issues.extend(check_outputs(work,plan,load(args[2]),data['manuscript'],data['portfolio']))
                if (load(inside(work,'job.json')).get('delivery_check') or (work/'rehearsal.json').exists()) and any(
                        t['task']!='proof' for t in plan['tasks'].values()):
                    if not call('rehearsal','check',work):
                        issues.append('履约排程与费用归属')
        except ERROR as exc:
            issues.append('逐项取材与正文追溯 '+str(exc))
    if 'commercial' in data and row.get('bidder') and row['bidder']!=data['commercial'].get('bidder'):
        issues.append('核对登记投标主体与商务清单')
    scenes=data.get('portfolio',{}).get('scenes',[])
    for rel in scenes if isinstance(scenes,list) else []:
        if not call('review_scene','check',inside(work,rel)):
            issues.append('场景 '+rel)
    try:
        cross_check(data,issues)
    except ERROR as e:
        issues.append('联查 '+str(e))
    if not draft:
        try:
            path=inside(work,'volume.json')
            volume=load(path)
            same(volume,key,num)
            docs=volume.get('documents')
            require(isinstance(docs,dict) and docs, '缺最终分册清单')
            require(all(Path(n).name==n and n.lower().endswith('.pdf') for n in docs),
                    '分册放在本版目录，使用 PDF 文件名')
            pdfs=[inside(work,n) for n in docs]
            options=['--check-reading'] if trace_required else []
            if not call('review_bid','final',path,*pdfs,*options,cache=cache):
                issues.append('整包页数、限页、证据或原句定位')
            cross_check_final(data,volume,issues)
        except ERROR as e:
            issues.append('成册 '+str(e))
    if issues:
        print(key,'需补核',' | '.join(issues))
    else:
        print(key,'本轮专项检查完成，未验整包。' if draft else '内部记录检查完成，仍须人工核原件、版面与递交动作。')
    return not issues


def cross_check(data,issues):
    manuscript=data.get('manuscript',{})
    docs=manuscript.get('documents',{})
    panel=data.get('panel',{})
    if set(docs)!=set(panel.get('drafts',[])):
        issues.append('长文与评审稿件列表不一致')
    commercial=data.get('commercial',{})
    quote={line['id']:line for line in commercial.get('quote',[])}
    matched=set()
    for item in manuscript.get('facts',[]):
        link=item.get('commercial_id')
        if link is None:
            continue
        require(link in quote and link not in matched,'报价关联项无对应行或重复 '+str(link))
        row=quote[link]
        matched.add(link)
        if row['unit']!=item['unit'] or Decimal(str(row['qty']))!=Decimal(str(item['value'])):
            issues.append('正文参数与报价数量或单位冲突 '+str(link))
    if quote:
        print('已关联报价数量',len(matched),'/',len(quote),'未关联行须按原件另核')
        if quote.keys()-matched and not filled(manuscript.get('unlinked_basis')):
            issues.append('未关联的报价行须说明逐行复核依据 '+','.join(sorted(quote.keys()-matched)))


def cross_check_final(data,volume,issues):
    panel=data.get('panel',{})
    if set(volume['documents'])!=set(panel.get('drafts',[])):
        issues.append('成册 PDF 与送审文件不一致')
    if Decimal(str(panel['technical_total']))!=Decimal(str(volume['technical_total'])):
        issues.append('评审核定技术总分与目录不符')
    expected=[(x['name'],Decimal(str(x['max']))) for x in volume['locked_outline'] if x['max'] is not None and Decimal(str(x['max']))>0]
    got=[(x['name'],Decimal(str(x['max']))) for x in panel['criteria']]
    if expected!=got:
        issues.append('评审项名称、顺序或分值与评分目录不符')


def prepare(work,key,num):
    for name in MODULES:
        path=work/(name+'.json')
        if path.exists():
            existing=load(inside(work,path.name))
            same(existing,key,num)
            if name=='panel':
                compare_prior(work,key,num,existing)
            print('已保留',path.name)
        else:
            if name=='panel':
                prev,_=prior(work,key,num)
                if prev is not None:
                    require(call('panel','revise',prev,path),'上一版评审待复核')
                    item=load(path)
                    if item['revision']!=num:
                        item['revision']=num
                        path.write_text(json.dumps(item,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
                    continue
            require(call(name,'init',path,'--package',key,'--revision',str(num)),
                    '未能建立模板 '+name)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    cmds=p.add_subparsers(dest='cmd',required=True)
    create=cmds.add_parser('new',help='从 JSON 数组或 CSV 新建批次')
    create.add_argument('queue',type=Path)
    create.add_argument('root',type=Path)
    create.add_argument('--mode', choices=('A','B','C'), default='B',
                        help='A 全程协同、B 关键节点协同（默认）、C 分步指令')
    for action in ('resume','prepare','record','revise','audit','learn'):
        s=cmds.add_parser(action)
        s.add_argument('root',type=Path)
        s.add_argument('package',nargs=None if action in ('record','revise') else '?')
        if action=='revise':
            s.add_argument('--reason',required=True)
            s.add_argument('--mode',choices=('A','B','C'),help='仅按人工明确要求切换，默认继承')
        if action=='record':
            s.add_argument('--stage',choices=STAGES,required=True)
            s.add_argument('--by',required=True)
            s.add_argument('--next',required=True)
            s.add_argument('files',nargs='+')
        if action=='audit':
            s.add_argument('--draft',action='store_true')
    a=p.parse_args()
    root=a.root.resolve()
    if a.cmd=='new':
        rows=read_queue(a.queue)
        root.mkdir()
        write(root/'batch.json',rows)
        for row in rows:
            base=root/row['package']
            base.mkdir()
            make_revision(base,row,1,'核实正式文件、截止时间与包号',a.mode)
        for warning in conflicts(rows):
            print(warning)
        return 0
    rows=validate(load(inside(root,'batch.json')))
    if a.package:
        require(any(r['package']==a.package for r in rows),'批次中无该包')
    fail=False
    if a.cmd in ('resume','audit'):
        for warning in conflicts(rows):
            print(warning)
    if a.cmd=='learn':
        return int(not call('outcomes','report',root,*([a.package] if a.package else [])))
    for row in sorted(rows,key=lambda x:instant(x['due']) if x.get('due')
                      else datetime.min.replace(tzinfo=timezone.utc)):
        key=row['package']
        if a.package and key!=a.package:
            continue
        try:
            base=inside(root,key,False)
            work,num=revision(base)
            context(work,row,num)
            if a.cmd=='revise':
                from decisions import Log
                log=Log(work)
                require(not any(c['state']=='stop' for c in log.items.values()),
                        '本包已停止，须人工明确重开')
                make_revision(base,row,num+1,a.reason,a.mode or log.mode)
            elif a.cmd=='record':
                record(work,a)
            elif a.cmd=='prepare':
                prepare(work,key,num)
            else:
                msg,stale=latest(work)
                due=row.get('due')
                timing='期限待核' if not due else ('所记期限已过 '+due if instant(due)<=datetime.now(timezone.utc) else due)
                print(key,work.name,timing,msg,flush=True)
                fail |= stale
                if a.cmd=='resume':
                    from decisions import Log
                    log=Log(work)
                    log.status()
                    if (work/'signal.json').exists():
                        from capabilities import load_plan, resume
                        fail |= resume(work, load_plan(work))
                    elif log.job.get('capability_check'):
                        print('尚未生成整包派工。先核原件和技术起点，规划时须逐项评估能力。')
                    fail |= any(c['state']=='changed' for c in log.items.values())
                if a.cmd=='audit':
                    if stale:
                        print('旧记录待更新，不能通过联合预审。')
                    fail |= not audit(work,row,num,a.draft)
        except ERROR as e:
            print(key,'待处理',e)
            fail=True
    return int(fail)


if __name__=='__main__':
    for stream in (sys.stdout,sys.stderr):
        if hasattr(stream,'reconfigure'):
            stream.reconfigure(encoding='utf-8')
    try:
        sys.exit(main())
    except ERROR as exc:
        sys.exit('批次未完成。'+str(exc))
