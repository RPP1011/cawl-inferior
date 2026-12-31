"""Offline, example-driven filling. Requires only teach.py, policy.py, closure.py and the standard library."""
from __future__ import annotations
from pathlib import Path
from policy import Portfolio
from teach import apply
import argparse,csv,io,json,re,sys
def route(prediction,mode):
    text,admit,strict,guard,src=prediction
    if text is None:return False
    return {'direct':True,'agree':admit,'check':strict,'all':guard}[mode]
def safe_cell(s):
    # Review files may be opened in spreadsheet software.
    if re.match(r'^\s*[=+@-]',s) and not re.fullmatch(r'[-+]?\d+(?:\.\d+)?',s):return "'"+s
    return s
def dispatch(model,x,mode='agree'):
    decision=model.predict(x)
    if route(decision,mode):
        return dict(action='fill',value=decision[0])
    return dict(action='review',value=None)
def describe(atom,inputs):
    if atom[0]=='const':return str(atom[1])
    if atom[0]=='read':
        field=inputs[atom[1]];part=atom[2]
        if part=='whole':return field
        if part=='len':return '字符数('+field+')'
        if part=='count':return '词数('+field+')'
        if part==-1:return '末位数值('+field+')'
        return f'{field}中的第{part+1}个数'
    op,l,r=atom
    a,b=describe(l,inputs),describe(r,inputs)
    if op in ('max','min','absdiff'):return f'{op}({a}, {b})'
    sign={'*':'×','/':'÷'}.get(op,op)
    return f"({a} {sign} {b})"
def fill(raw,inputs,target,mode='agree'):
    rows=list(csv.reader(io.StringIO(raw.lstrip('\ufeff'),newline='')))
    if not rows or len(rows[0])!=len(set(rows[0])):raise ValueError('请提供一行互不重复的列名。')
    h,*body=rows
    if target in inputs or not inputs or any(k not in h for k in inputs+[target]):raise ValueError('请指定表中已有的输入列和另一列作为目标列。')
    if any(len(row)!=len(h) for row in body):raise ValueError('每行的字段数须与表头一致。')
    if len(body)>50000:raise ValueError('请按五万行一批处理。')
    ii=[h.index(c) for c in inputs];j=h.index(target)
    X=[[row[i] for i in ii] for row in body];Y=[row[j] for row in body]
    examples={};unknown=[]
    for i,(x,y) in enumerate(zip(X,Y)):
        if y=='':
            unknown.append(i);continue
        if tuple(x) in examples and examples[tuple(x)]!=y:raise ValueError('相同输入对应多个结果，请先核对示例或补一列用于区分的输入。')
        examples[tuple(x)]=y
    if not examples:raise ValueError('先在目标列填入几行示例。')
    # Fit to at most twelve labelled rows. Reserve any remaining labels as extra checks.
    ex=list(examples.items())
    model=Portfolio(ex[:12])
    failed=any(model.predict(x)[0]!=y for x,y in ex[12:])
    out=io.StringIO(newline='');writer=csv.writer(out,lineterminator='\n')
    fields=['处理状态','建议复核']
    if set(h)&set(fields):raise ValueError('请先移除上次导出的处理状态和建议复核列。')
    writer.writerow([safe_cell(s) for s in h+fields])
    pending=[];count=0;view=[]
    for i,(row,x) in enumerate(zip(body,X)):
        output=row[:];status='原有';suggest=''
        if row[j]=='':
            y=model.predict(x)
            if not failed and route(y,mode) and y[0] and safe_cell(y[0])==y[0]:
                output[j]=y[0];status='已填';count+=1
            else:
                pending.append(i);status='待核对';suggest=y[0] or ''
        cells=[safe_cell(v) for v in output+[status,suggest]]
        if i<30:view.append(cells)
        writer.writerow(cells)
    nextrow=pending[model.suggest([X[i] for i in pending[:50]])]+2 if pending else None
    formula=''
    if model.invented and model.invented[0][1][0]=='number' and not model.primary:
        formula=target+' = '+describe(model.invented[0][1][1],inputs)
    return dict(formula=formula,csv=out.getvalue(),filled=count,review=len(pending),examples=len(ex),nextrow=nextrow,columns=h+fields,preview=view,failed_validation=failed,
        program=model.primary[0][1] if model.primary else None)
if __name__=='__main__':
    p=argparse.ArgumentParser(description='根据已填写的目标列推断一条规则，生成新 CSV 和待核对标记。')
    p.add_argument('source',type=Path);p.add_argument('destination',type=Path)
    p.add_argument('--inputs',nargs='+',required=True);p.add_argument('--target',required=True)
    p.add_argument('--mode',choices=['agree','check','all','direct'],default='agree')
    args=p.parse_args()
    result=fill(args.source.read_text(encoding='utf-8-sig'),args.inputs,args.target,args.mode)
    with args.destination.open('x',encoding='utf-8-sig',newline='') as w:w.write(result['csv'])
    print(json.dumps({k:v for k,v in result.items() if k not in ('csv','preview','columns')},ensure_ascii=False,indent=2))
