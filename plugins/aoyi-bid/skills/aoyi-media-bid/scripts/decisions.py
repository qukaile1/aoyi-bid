#!/usr/bin/env python3
"""Local decision log for a single bid lot and revision. See references/collaboration.md."""
import argparse
import json
from pathlib import Path
import re
import sys
import unicodedata

import workbench as wb

STEPS = dict(intake='01 招标解析', research='02 项目研究', art='03 策略与创意',
             plan='04 标书规划', draft='05 样章', bulk='05 批量正文',
             business='06 商务', review='07 模拟评审', assembly='08 合册终审')
KEY = ('intake', 'art', 'plan', 'draft', 'business', 'assembly')
LABELS = dict(ask='等待确认', hold='暂缓', revise='返工后再问', stop='停止本包',
              approve='已确认', changed='依据有变，重新提问', reopen='已撤回，重新提问')
MODES = {'A':'全程协同','B':'关键节点协同','C':'分步指令'}
need = wb.require


def index(step):
    return list(STEPS).index(step) if step in STEPS else len(STEPS)


def real(s):
    return wb.filled(s) and s.strip().casefold() not in {
        '待补','无','待定','默认','自动','不确定','暂不清楚','none','null','todo','tbd','...','？'}


def check_person(by, reply):
    need(real(by) and real(reply) and by.strip().casefold() not in
         {'ai','codex','assistant','system','智能体','系统','自动确认','默认用户'},
         '需记录实际人工答复及确认人或岗位，不能代选')
    need(reply.strip().casefold() not in {'好','好的','可以','继续','收到','ok','yes','同意','随便','按默认','你决定'},
         '答复未指明所选事项，请明确确认')


def check_command(op,by,reply,step=None):
    check_person(by,reply)
    text=re.sub(r'\s+','',unicodedata.normalize('NFKC',reply)).rstrip('。.!！').lower()
    if op=='reopen':
        need(text in {'确认重开','重新开启','重新开启本包','撤回确认','确认撤回','重开本包'},
             '请人明确回复“确认重开”或“撤回确认”')
        return
    aliases=dict(intake='招标解析|审标|解析招标文件',research='采购人研究|项目研究',
                 art='策略与创意|策略创意|创意|创意方案',plan='标书规划|技术标目录|评分目录|目录',
                 draft='技术样章|样章|代表性样章',bulk='批量正文|批量技术正文|技术标正文',
                 business='商务|商务标|核价|商务核价',review='模拟评审|六岗模拟评审',
                 assembly='合册|合册终审|合册预审|终审')
    pattern=r'(?:请)?(?:只|仅)?(?:开始|做|查|列|编写|检查|执行|启动|生成|进行)(?:'+step+'|'+aliases[step]+r')(?:[,，]?(?:做完就停|完成后停下|做完停下))?'
    need(re.fullmatch(pattern,text),'请人明确指定该步，例如“开始 '+step+'”')


def selected(reply, key, option):
    # Fail closed on negation, mixed choices and compound instructions.
    s = unicodedata.normalize('NFKC',reply.strip()).rstrip('。.!！').strip()
    label=unicodedata.normalize('NFKC',option['label'].strip()).rstrip('。.!！').strip()
    return (s == label or re.fullmatch(key+r'(?:[.、:) ]\s*)'+re.escape(label),s) is not None
            or re.fullmatch(r'(?:我)?(?:确认|选择|选|同意|采用|按|确认选择)?\s*(?:选项|方案)?\s*'
                            +key+r'(?:项|方案)?', s.upper()) is not None)


def edit_request(reply):
    """Only a concrete local edit can trigger rework. Never use this to approve."""
    s=re.sub(r'\s+','',unicodedata.normalize('NFKC',reply)).rstrip('。.!！')
    part=r'(?:第[一二三四五六七八九十百零两0-9]+[页段章节行]|样章|封面|目录|海报|正文|主视觉|开头|结尾|标题|主标题|副标题|文案|配色|字号|图片|插图|图注)'
    target=part+r'(?:的?'+part+r'){0,3}'
    prefix=r'(?:请)?(?:本包|这个包|当前包)[:,]?(?:请)?(?:仅|只)?'
    if re.search(r'包|标段|如果|前提|条件|否则|除非|的话|也许|可能|或者|还是|同意|通过|确认|批准|'
                 r'提交|递交|报价|定价|签章|用印|外发|发布|然后|顺便|同时|并|再|若|选|就|或|待定|随便|看看',
                 re.sub('^'+prefix,'',s)):
        return False
    change=r'(?:把|将)?'+target+r'(?:改成|改为|换成|换为|调整为)[\w“”「」《》]{1,60}'
    return bool(re.fullmatch(prefix+r'(?:(?:改|修改|重写|删掉|删除|精简|缩短|改写)'+target+
                             r'|'+change+r')(?:,?其他不变)?',s))


def matches_card(card,text,edit):
    if edit:
        return [k for k,v in card['options'].items() if card['kind']=='gate' and v['action']=='revise']
    names=(card['question'].strip().rstrip('？?。:：'),card['id'].rsplit('/',1)[1],'本包','这个包','当前包')
    forms=[text]
    for name in names:
        if name and text.startswith(name):
            forms.append(text[len(name):].lstrip(' :：'))
    return [k for k,v in card['options'].items() if any(selected(s,k,v) for s in forms)]


def check_reopen(card,by,reply):
    check_person(by,reply)
    if card['kind']=='gate' and card['state']=='approve' and edit_request(reply):
        return
    check_command('reopen',by,reply)


def object_fields(pairs):
    d={}
    for k,v in pairs:
        need(k not in d,'重复字段 '+k)
        d[k]=v
    return d


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'),object_pairs_hook=object_fields)


def validate(card):
    need(isinstance(card,dict) and card.get('kind') in ('gate','doubt','major')
         and card.get('stage') in STEPS, '指明阶段和 gate、doubt 或 major')
    for key in ('role','question','basis','reason'):
        need(real(card.get(key)), '确认卡缺 '+key)
    options=card.get('options')
    need(isinstance(options,dict) and 2<=len(options)<=5 and
         set(options)==set('ABCDE'[:len(options)]), '请给出 A 起连续的 2 至 5 个选项')
    need(card.get('recommend') in options,'缺推荐项或编号不符')
    labels=set()
    for key,opt in options.items():
        need(isinstance(opt,dict) and real(opt.get('label')) and real(opt.get('impact'))
             and opt.get('action') in ('approve','revise','hold','stop'),key+' 缺选项、影响或处理方式')
        labels.add(opt['label'].strip())
    need(len(labels)==len(options) and any(o['action']!='approve' for o in options.values()),
         '方案不可重复，并保留补充、修改、暂缓或停止的选择')
    need(isinstance(card.get('files',[]),list),'files 须为相对文件名列表')
    if card['kind']=='gate':
        need(card.get('files'),'阶段确认须有可查看成果或明确不适用的依据文件')
    if card.get('replace') is not None:
        need(real(card['replace']),'缺被替换的确认卡号')


def describe(card,grouped=False):
    print(card['id'],'' if grouped else STEPS[card['stage']],LABELS[card['state']],'｜',card['role'])
    print(card['question'],'\n依据与风险',card['basis'])
    for k,v in sorted(card['options'].items()):
        print(' ',k, v['label'],'·',v['impact'])
    print('建议',card['recommend'],card['reason'])
    if card['hashes']:
        print('关联成果','、'.join(card['hashes']))
    if 'answer' in card:
        item=card['answer']
        print('上次答复',item['by'],item['reply'],item['at'])


class Log:
    def __init__(self,folder):
        self.work=folder.resolve()
        self.job=read(wb.inside(self.work,'job.json'))
        self.package=self.work.parent.name
        need(re.fullmatch('R[0-9]{4}',self.work.name),'请选择标包版次目录')
        self.rev=int(self.work.name[1:])
        wb.same(self.job,self.package,self.rev)
        self.mode=self.job.get('mode','B')
        need(self.mode in MODES,'未知协同模式')
        self.gates=KEY if self.mode=='B' else tuple(STEPS)
        self.scope=dict(package=self.package,revision=self.rev,mode=self.mode,
                        job_digest=wb.digest(self.work/'job.json'))
        self.directory=wb.inside(self.work,'decisions',False)
        self.items={}
        self.events=[]
        self.active=None
        if self.directory.exists():
            need(self.directory.is_dir(),'决策记录目录异常')
            for i,file in enumerate(sorted(self.directory.glob('*.json')),1):
                need(file.name==f'{i:06d}.json','决策记录不连续，请找回原始记录')
                event=read(wb.inside(self.directory,file.name))
                need(event['scope']==self.scope and event['seq']==i,'记录与标包、版次或模式不符')
                self.apply(event)
        self.refresh()

    def ref(self,n):
        return f'{self.package}/{self.work.name}/Q{n:04d}'

    def apply(self,event):
        op=event['op']
        if op=='carry':
            for n,c in enumerate(event['cards'],1):
                validate(c)
                need(c['state']=='approve' and c['hashes'] and
                     index(c['stage'])<index(event['before'])<=index('business'),
                     '只可沿用有依据且未受影响的早期确认')
                ref=self.ref(event['seq'])+f'-{n}'
                self.items[ref]=dict(c,id=ref,origin=c['id'])
        elif op=='ask':
            c=event['card']
            validate(c)
            if c.get('replace'):
                old=self.items.pop(c['replace'])
                if old['state']=='approve':
                    self.invalidate(old['stage'],'changed')
            # A newly discovered doubt suspends any sign-off it affects immediately.
            if c['kind']!='gate':
                for prev in self.items.values():
                    if (prev['state']=='approve' and prev['kind']=='gate'
                            and index(prev['stage'])>=index(c['stage'])):
                        prev['state']='changed'
            self.items[self.ref(event['seq'])]=dict(c,state='ask',id=self.ref(event['seq']))
        elif op=='start':
            check_command(op,event['by'],event['reply'],event['stage'])
            self.active=event['stage']
        elif op=='answers':
            choices=self.resolve(event['by'],event['reply'],event['choices'])
            need(choices==event['choices'],'多项答复与所选事项不一致')
            for ref,key in choices.items():
                self.record_answer(dict(event,id=ref,choice=key))
        elif op in ('answer','reopen'):
            c=self.items[event['id']]
            check_person(event['by'],event['reply'])
            if op=='answer':
                key=event['choice']
                option=c['options'][key]
                raw=event['reply'].strip()
                need(selected(raw,key,option) or key in matches_card(c,raw,edit_request(raw)),
                     '答复和选项不一致')
                self.record_answer(event)
            else:
                check_reopen(c,event['by'],event['reply'])
                self.invalidate(c['stage'],'reopen')
                c['state']='reopen'
                self.active=None
        else:
            raise ValueError('未识别的决策记录')
        self.events.append(event)

    def record_answer(self,event):
        c=self.items[event['id']]
        c['state']=c['options'][event['choice']]['action']
        c['answer']=event
        if c['kind']=='gate' and c['state']=='approve':
            self.active=None

    def invalidate(self,step,state):
        for c in self.items.values():
            # Reopening a decision never releases a different unresolved issue.
            if state=='reopen' and c['kind']!='gate' and c['state'] in ('ask','hold','changed'):
                continue
            if index(c['stage'])>=index(step) and c['state'] not in ('stop','reopen'):
                c['state']=state

    def refresh(self):
        for c in self.items.values():
            if c['state'] in ('reopen','stop','revise'):
                continue
            try:
                unchanged=all(wb.digest(wb.inside(self.work,n))==v for n,v in c['hashes'].items())
            except wb.ERROR:
                unchanged=False
            # A standalone decision made before dispatch cannot approve a later whole-lot plan.
            if (c['kind']=='gate' and index(c['stage'])>=index('plan')
                    and ((self.work/'signal.json').exists() or (self.work/'capabilities.json').exists())):
                required={'signal.json','capabilities.json','capabilities.lock.json'}
                if c['stage']=='assembly':
                    required.add('answers.json')
                unchanged = unchanged and required.issubset(c['hashes'])
            if not unchanged:
                self.invalidate(c['stage'],'changed')

    def append(self,op,**payload):
        need(wb.revision(self.work.parent)[0]==self.work,'仅能操作当前版，旧版保留追溯')
        event=dict(seq=len(self.events)+1,scope=self.scope,at=wb.stamp(),op=op,**payload)
        self.directory.mkdir(exist_ok=True)
        # A single writer per lot. Concurrent stale writers fail rather than overwrite.
        wb.write(self.directory/f"{event['seq']:06d}.json",event)
        self.apply(event)
        self.refresh()

    def approved(self,step):
        return any(c['stage']==step and c['kind']=='gate' and c['state']=='approve'
                   for c in self.items.values())

    def carry(self,before,reason):
        """Reuse prior evidence only up to the explicitly assessed change boundary."""
        need(not self.events and self.rev>1 and self.mode!='C' and real(reason)
             and before in STEPS and index(before)<=index('business'),
             '仅在空白新版按更正范围沿用，商务和终审必须重核')
        prev=Log(wb.inside(self.work.parent,f'R{self.rev-1:04d}',False))
        need(prev.mode==self.mode and prev.job['intake']==self.job['intake']
             and not any(c['state']=='stop' for c in prev.items.values()),
             '原包登记、模式或停办状态不允许沿用')
        need(index(before)<=index('plan') or not (prev.work/'signal.json').exists(),
             '整包规划凭证与版次绑定，沿用范围最晚选 --before plan')
        prev.require_prior(before)
        cards=[c for c in prev.items.values() if index(c['stage'])<index(before)]
        need(cards and all(c['state']=='approve' and c['hashes'] for c in cards),
             '所选范围有未确认或无依据事项，请缩小范围')
        for c in cards:
            for name,h in c['hashes'].items():
                need(wb.digest(wb.inside(self.work,name))==h,'依据有变，不能沿用 '+name)
        self.append('carry',cards=cards,before=before,reason=reason)
        self.status()

    def require_prior(self,step,diagnostic=False):
        prior=[s for s in self.gates if index(s)<index(step)]
        if self.mode=='C' and step!='final' and not diagnostic:
            prior=['draft'] if step=='bulk' else []
        for prev in prior:
            need(self.approved(prev),STEPS[prev]+' 尚未确认，先给选项等人选择')

    def guard(self,step,starting=False,diagnostic=False):
        need(step in STEPS or step=='final','阶段无效')
        for c in self.items.values():
            need(c['state']!='stop',c['id']+' 已停止本包，等待人工重新开启')
            if index(c['stage'])<=index(step) and c['state']!='approve':
                # Rework at the same step is allowed, but never its downstream actions.
                rework=c['state']=='revise' or (c['state']=='reopen' and c['kind']=='gate')
                if rework and step==c['stage'] and not diagnostic:
                    continue
                raise ValueError(c['id']+' '+LABELS[c['state']]+' · '+c['question'])
        self.require_prior(step,diagnostic)
        if step!='final' and not diagnostic:
            need(not self.approved(step),STEPS[step]+' 已确认，改动前须重开')
            if self.mode=='C' and not starting:
                need(self.active==step, 'C 模式仅执行人工指定的一步，等待本步指令')

    def bound_final(self):
        """Final sign-off is specific to the exact rendered files being checked."""
        for step,name in [('business','commercial.json'),('assembly','volume.json')]:
            gate=next((c for c in self.items.values() if c['stage']==step and
                       c['kind']=='gate' and c['state']=='approve'),None)
            need(gate and name in gate['hashes'],STEPS[step]+' 缺对应清单的确认')
            if step=='assembly':
                docs=read(wb.inside(self.work,name)).get('documents',{})
                need(docs and set(docs)<=set(gate['hashes']),'终审未关联本次实际分册')

    def ask(self,data):
        validate(data)
        wb.same(data,self.package,self.rev)
        need(not set(data).intersection({'state','answer','id','hashes'}),'不能在问题里预填结果')
        step=data['stage']
        replaced=data.get('replace')
        if replaced:
            old=self.items[replaced]
            need(old['stage']==step and old['kind']==data['kind'] and
                 old['state'] in ('changed','revise','reopen','hold','ask'),
                 '只能替换同阶段同类型的待重问事项')
        need(not any(c['state']=='stop' for c in self.items.values()),'已停止，先由人明确重开')
        if data['kind']=='gate':
            need(not any(c['stage']==step and c['kind']=='gate' and c['id']!=replaced
                         for c in self.items.values()),'该阶段已有确认卡')
            self.require_prior(step)
            if self.mode=='C':
                need(self.active==step or replaced,'C 模式须先收到本步指令')
        hashes={}
        for name in data.get('files',[]):
            p=wb.inside(self.work,name)
            need(p.relative_to(self.work).parts[0] not in ('decisions','records','job.json'),
                 '请关联项目依据或阶段成果')
            hashes[name]=wb.digest(p)
        if data['kind']=='gate':
            if index(step)>=index('plan') and ((self.work/'signal.json').exists() or (self.work/'capabilities.json').exists()):
                from capabilities import gate
                hashes.update(gate(self.work,step,self))
                if step=='assembly':
                    from reading import read_index
                    try:
                        _, gaps = read_index(self.work, read(wb.inside(self.work,'volume.json')))
                    except (RuntimeError, ImportError) as exc:
                        raise ValueError('终审前先核逐条应答页 '+str(exc)) from exc
                    need(not gaps, '终审前先处理阅读缺项 '+'、'.join(gaps[:6]))
            if step=='business' and (self.work/'commercial.json').exists():
                hashes['commercial.json']=wb.digest(wb.inside(self.work,'commercial.json'))
            if step=='assembly' and (self.work/'volume.json').exists():
                vol=wb.inside(self.work,'volume.json')
                hashes['volume.json']=wb.digest(vol)
                for n in read(vol).get('documents',{}):
                    hashes[n]=wb.digest(wb.inside(self.work,n))
        self.append('ask',card=dict(data,hashes=hashes))
        describe(self.items[self.ref(len(self.events))])

    def resolve(self,by,reply,refs=None):
        """Resolve a whole reply before writing. No positional or partial answers."""
        check_person(by,reply)
        need(not re.search(r'另一个包|另一包|其他包|其它包|别的包|跨包|如果|除非|前提是|视情况|暂选',
                           re.sub(r'\s+','',reply)),'涉及其他标包或附带条件，先澄清')
        need(not any(x['state']=='stop' for x in self.items.values()),'本包已停止')
        pending=[self.items[r] for r in (self.items if refs is None else refs)
                 if self.items[r]['state'] in ('ask','hold')]
        edit=edit_request(reply)
        if edit:
            need(sum(c['kind']=='gate' for c in pending)==1,'请明确要修改哪个阶段的成果')
        # Existing full option labels may contain punctuation, including "A、标签".
        whole=edit or (len(pending)==1 and matches_card(pending[0],reply.strip(),False))
        parts=[reply] if whole else re.split(r'[,，;；、\n]+',reply.strip())
        result={}
        for part in parts:
            matches=[(c['id'],k) for c in pending for k in matches_card(c,part.strip(),edit)]
            need(len(matches)==1,'答复无法唯一对应本版待决事项，请明确问题和选择')
            ref,key=matches[0]
            need(ref not in result,'同一问题有多个答复')
            result[ref]=key
        cards=[self.items[r] for r in result]
        need(len({(c['stage'],c['role']) for c in cards})==1,'只可合并同阶段、同一岗位的选择')
        for ref,key in result.items():
            c=self.items[ref]
            action=c['options'][key]['action']
            need(len(result)==1 or action!='stop','停止本包须单独确认')
            if c['kind']=='gate' and action=='approve':
                self.require_prior(c['stage'])
                need(not any(i!=ref and x['state']!='approve' and index(x['stage'])<=index(c['stage'])
                             for i,x in self.items.items()),'先解决本阶段或此前未决事项，再确认成果')
        return result

    def answer(self,ref,key,by,reply):
        self.refresh()
        if ref is None:
            need(key is None,'请同时指定问题和选项')
            choices=self.resolve(by,reply)
            self.append('answers',choices=choices,by=by,reply=reply)
        else:
            need(key is not None,'请同时指定问题和选项')
            key=key.strip().upper()
            choices=self.resolve(by,reply,[ref])
            need(choices=={ref:key},'答复与所选项不一致')
            self.append('answer',id=ref,choice=key,by=by,reply=reply)
        for r,k in choices.items():
            c=self.items[r]
            print(r,LABELS[c['state']],c['options'][k]['label'])

    def status(self):
        print('协同模式',self.mode, MODES[self.mode])
        for step,title in STEPS.items():
            pending=[c for c in self.items.values() if c['stage']==step and c['state']!='approve']
            if pending:
                print(title,'待处理',len(pending),'项')
                for c in pending:
                    describe(c,grouped=True)
        for c in self.items.values():
            if c['state']=='approve':
                a=c['answer']
                print(c['id'],c['question'],a['by'],a['choice'],c['options'][a['choice']]['label'],
                      '沿用 '+c['origin'] if c.get('origin') else '')
        approved=[STEPS[s] for s in STEPS if self.approved(s)]
        if approved:
            print('已确认','、'.join(approved))
        if self.mode=='C':
            print('本次仅做',STEPS.get(self.active,'等待本步指令'))
            return
        nxt=next((s for s in self.gates if not self.approved(s)),None)
        print('下一确认点 '+STEPS[nxt] if nxt else '阶段记录已齐，仍需核对未决事项和实际文件。')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    subs=parser.add_subparsers(dest='op',required=True)
    for op in ('status','history','ask','answer','check','start','reopen','carry'):
        p=subs.add_parser(op)
        p.add_argument('folder',type=Path)
        if op=='carry':
            p.add_argument('--before',choices=list(STEPS)[:index('business')+1],required=True)
            p.add_argument('--reason',required=True)
        if op=='ask':
            p.add_argument('card',type=Path)
        if op=='reopen':
            p.add_argument('id')
        if op=='answer':
            p.add_argument('id',nargs='?')
            p.add_argument('choice',nargs='?')
        if op in ('check','start'):
            p.add_argument('stage',choices=list(STEPS)+(['final'] if op=='check' else []))
        if op in ('answer','reopen','start'):
            p.add_argument('--by',required=True)
            p.add_argument('--reply',required=True)
    a=parser.parse_args()
    log=Log(a.folder)
    if a.op=='carry':
        log.carry(a.before,a.reason)
    elif a.op=='ask':
        log.ask(read(a.card))
    elif a.op=='answer':
        log.answer(a.id,a.choice,a.by,a.reply)
    elif a.op=='reopen':
        need(a.id in log.items,'未找到本版确认卡')
        need('answer' in log.items[a.id],'尚未作答，请先处理该问题')
        check_reopen(log.items[a.id],a.by,a.reply)
        log.append('reopen',id=a.id,by=a.by,reply=a.reply)
        log.status()
    elif a.op=='start':
        check_command(a.op,a.by,a.reply,a.stage)
        need(log.mode=='C' and not log.active,'仅在 C 模式等待本步指令时使用')
        log.guard(a.stage,starting=True)
        log.append('start',stage=a.stage,by=a.by,reply=a.reply)
        log.status()
    elif a.op=='check':
        need(wb.revision(log.work.parent)[0]==log.work,'旧版只准查看')
        log.guard(a.stage)
        if (log.work/'signal.json').exists() and index(a.stage)>index('plan'):
            from capabilities import gate
            gate(log.work,tuple(STEPS)[index(a.stage)-1],log)
        if a.stage=='final':
            log.bound_final()
        if any(c['stage']==a.stage and c['state'] in ('revise','reopen') for c in log.items.values()):
            print('仅可按要求修改并重新给出选项，等待确认。')
        else:
            print(STEPS.get(a.stage,'终审记录'),'可按已确认范围继续，未授权定价、签章、递交或对外发布。')
    elif a.op=='history':
        for e in log.events:
            print(e['at'],e['op'],e.get('choices') or e.get('id') or e.get('stage') or log.ref(e['seq']),
                  e.get('by',''),e.get('reply',''),e.get('card',{}).get('question',''),
                  e.get('reason',''))
            for k,v in e.get('card',{}).get('options',{}).items():
                print(k,v['label'],v['impact'])
    else:
        log.status()


if __name__=='__main__':
    try:
        main()
    except wb.ERROR as exc:
        sys.exit('协同暂停。'+str(exc))
