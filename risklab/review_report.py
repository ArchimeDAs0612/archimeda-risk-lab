"""Self-contained visual comparison of saved, aggregate review outcomes."""
import json


def render(result):
    payload = json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    return PAGE.replace("__RESULT__", payload.replace("<", "\\u003c"))


PAGE = r'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>谁值得优先复核？ · Archimeda Risk Lab</title>
<style>
*{box-sizing:border-box}body{margin:0;color:#172d37;background:#f7f8f5;font:16px/1.7 system-ui,"PingFang SC",sans-serif;font-variant-numeric:tabular-nums}
main{max-width:1040px;margin:auto;padding:0 30px 52px}header{background:#102e37;color:#fff;padding:34px 0 36px;border-top:5px solid #6ad3b0}
header>div{max-width:1040px;padding:0 30px;margin:auto}h1{font-size:clamp(30px,5vw,52px);line-height:1.24;letter-spacing:-1px;margin:18px 0 12px}
h2{font-size:23px;line-height:1.35;margin:0 0 14px}p{margin:10px 0}header p{color:#d2e8e3;max-width:720px}small,.hint,footer{font-size:14px;color:#53686e}
header small{color:#89ddc0;letter-spacing:2px;font-weight:700}section{padding:28px 0;border-bottom:1px solid #c1d1cf}
.controls{display:flex;gap:12px 22px;flex-wrap:wrap;align-items:center;margin:14px 0 18px}label{font-size:14px;font-weight:600}
select{margin-left:7px;font:inherit;font-weight:500;border:1px solid #aec6c0;border-radius:6px;padding:7px;color:#173d40;background:white}
.cards{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:16px 0}.card{padding:16px 18px;background:white;border:1px solid #d2ddda;border-radius:9px}
b{color:#096657}.card strong{display:block;line-height:1.5;font-size:30px;color:#0b665b}.bad,.card .bad{color:#aa461b}
table{border-collapse:collapse;width:100%;font-size:15px;text-align:right}td,th{padding:9px 12px;white-space:nowrap;border-bottom:1px solid #dce2df}
th{background:#e9efeb;font-size:14px;font-weight:600}td:first-child,th:first-child{text-align:left}tr.focus{background:#ddf4e9;font-weight:650}
.flow{display:flex;border-radius:5px;overflow:hidden;min-height:20px;margin:20px 0 8px}.flow span:nth-child(1){background:#21556a}.flow span:nth-child(2){background:#398f80}.flow span:nth-child(3){background:#dda251}
.legend{display:flex;gap:14px;flex-wrap:wrap;font-size:14px}.legend span:before{content:"";display:inline-block;background:var(--c);height:10px;width:10px;margin-right:6px}
.wrap{overflow-x:auto;margin:14px 0}summary{cursor:pointer;color:#0b655c;font-weight:600}details{margin-top:14px}a{color:#06675d}footer{padding-top:22px}
code{overflow-wrap:anywhere}.note{background:#e6f1ed;padding:11px 15px;border-left:3px solid #2b8b73}
@media(max-width:680px){main,header>div{padding-left:16px;padding-right:16px}section{padding:22px 0}.cards{gap:6px}.card{padding:9px 7px}.card strong{font-size:22px}.card small{font-size:12px}td,th{padding:8px;font-size:13px}h2{font-size:20px}label{font-size:13px}}
</style></head><body>
<header><div><small>ARCHIMEDA RISK LAB　 /　决策实验</small>
<h1>复核名额有限，先看谁？</h1><p>一台设备曾关联多个账户。把它当成风险信号，会多拦多少人？当设备变成公共终端，原先的决定还站得住吗？</p></div></header>
<main>
<noscript>请开启 JavaScript 查看已保存的实验。</noscript>
<section><h2>01　让同一套规则面对两种环境</h2>
<div class="controls"><label>评价窗口<select id="window"><option value="stable">稳定 · 共享仍是风险信号</option><option value="shift">变化 · 新增公共终端</option></select></label>
<label>模拟种子<select id="seed"></select></label></div>
<div id="summary" class="cards" aria-live="polite"></div><div id="diagnostic"></div>
<details><summary>查看平均精确率、排序和概率误差</summary><div id="metrics"></div>
<p class="hint">两组逻辑回归均在早窗训练。关系模型只增加决策时已可见的同设备其他账户数，经 log(1+x) 变换。AP 和 AUC 越高越好，Brier 越低越好。AP 差值区间按设备成对重抽样，固定已训练的模型。</p></details></section>
<section><h2>02　把两条规则的重复命中扣掉</h2>
<div id="selection"></div><div id="union"></div><div id="policy"></div>
<p class="hint">上限为窗口账户的 15%。限额时保留固定规则，再按风险分从高到低填满剩余名额。按整批数据执行。损失 = 漏过的风险账户 × 6 + 拦下的正常账户。</p>
<details><summary>只在选择窗改变容量，检查什么情况下无解</summary><div id="limits"></div></details></section>
<section><h2>03　把相同的名额交给四种排序方法</h2>
<div class="controls"><label>复核比例<select id="fraction"><option>10%</option><option selected>25%</option><option>50%</option></select></label>
<label>复核能力<select id="quality"><option value="normal">符合预期</option><option value="stress">高质量证据失效</option></select></label></div>
<div id="review" aria-live="polite"></div>
<p class="hint">按价值排序会估算放回正常账户的好处，扣除误放风险账户的代价。压力测试保留名单，只改变复核可靠性。单次损失使用固定随机抽样，条件均值在这批真值与名单上对复核随机性取期望。</p></section>
<section><h2>04　换一批账户，结论还成立吗？</h2>
<p class="hint">固定主种子模型和阈值，每种环境另取 30 批账户。下表独立于上方种子和预算选择。差值为每千账户平均损失变化，负数表示前者代价更低。复核比例固定 25%。</p>
<div id="repeat"></div></section>
<section><h2>05　名单已入队，回执却丢了</h2><div id="receipt"></div>
<details><summary>逐个检查 9 种故障与重跑情形</summary><div id="cases"></div></details>
<p class="hint">本地 SQLite 接收端，每个试验使用独立队列。条件变化或接收端损坏时，保持原状并拒绝重发才算通过。</p></section>
<footer>独立合成数据 · 静态实验回放 · 无外部服务调用或实际支付操作<br>
<a href="https://github.com/ArchimeDAs0612/archimeda-risk-lab/blob/main/studies/review-study.md">研究设计与复现</a>　<a href="https://github.com/ArchimeDAs0612/archimeda-risk-lab/blob/main/studies/review-recovery.md">交付故障实验</a>　<button id="download">保存完整 JSON</button></footer>
</main><script id="results" type="application/json">__RESULT__</script>
<script>
"use strict";
const el=id=>document.getElementById(id), data=JSON.parse(el("results").textContent);
const set=(id,html)=>{el(id).innerHTML=html};
const num=n=>n.toFixed(3), sign=n=>(n>0?"+":"")+num(n);
function table(head, rows, focus=-1) {
  const cells=(values,t)=>values.map(v=>"<"+t+">"+v+"</"+t+">").join("");
  return '<div class="wrap"><table><thead><tr>'+cells(head,"th")+"</tr></thead><tbody>"+
    rows.map((r,i)=>'<tr class="'+(focus===i?'focus':'')+'">'+cells(r,"td")+"</tr>").join("")+"</tbody></table></div>";
}
function card(label,n,bad=false){
  return '<div class="card"><small>'+label+'</small><strong class="'+(bad?'bad':'')+'">'+n+"</strong></div>";
}
const methods={lottery:"随机抽取",highest:"高风险优先",lowest:"低风险优先",value:"预期价值优先"};
data.runs.forEach((r,i)=>el("seed").add(new Option(r.seed,i)));
function show(){
  const run=data.runs[+el("seed").value], w=el("window").value, inp=run.inputs[w], d=run.windows[w];
  const diag=d.diagnostics, j=d.joint, s=j.sets, guard=j.guard, cfg=run.frozen.choices.joint;
  set("summary",card("评价账户",inp.n)+card("关系 AP 差",sign(diag.delta_ap),diag.delta_ap<0)+card("超限账户",j.excess,j.excess>0));
  set("diagnostic","<p>共 "+inp.positives+" 个模拟风险账户，"+inp.cold+" 个账户没有可见的历史同设备用户。加入设备关系后，AP 从 <b>"+num(diag.local.ap)+"</b> 变为 <b>"+num(diag.score.ap)+"</b>，差值的 95% 重抽样区间为 ["+diag.paired_range.map(sign).join(", ")+"]。</p>");
  set("metrics",table(["输入","AP","AUC","Brier"],[["本地特征",diag.local],["加入关系",diag.score]].map(([k,x])=>[k,num(x.ap),num(x.auc),num(x.brier)])));
  set("selection","<p>固定规则要求本地分 ≥ 0.30。联合寻优后，可调规则要求关系分 ≥ <b>"+(cfg[0]/10000).toFixed(2)+"</b> 且历史关联账户 ≥ <b>"+cfg[1]+"</b>。两条命中任一即可入选。</p>");
  const segments=[["只中固定",s.fixed.n-s.overlap.n,"#21556a"],["同时命中",s.overlap.n,"#398f80"],["只中可调",s.adjustable.n-s.overlap.n,"#dda251"]];
  set("union",'<div class="flow">'+segments.map(a=>'<span style="width:'+100*a[1]/s.union.n+'%"></span>').join("")+'</div><div class="legend">'+segments.map(a=>'<span style="--c:'+a[2]+'">'+a[0]+" "+a[1]+"</span>").join("")+"</div>");
  const line=(name,r)=>[name,r.sets.union.n,r.excess,r.cost,r.guard.n,r.guard.cost];
  set("policy",table(["决策","原命中","超限","原损失","限额后","限额损失"],[["固定规则",s.fixed.n,0,j.fixed_cost,s.fixed.n,j.fixed_cost],line("单独选再合并",d.solo),line("联合选择",j)],2)+
    '<p class="note">容量 '+d.capacity+" 个。联合规则命中 "+s.fixed.n+" + "+s.adjustable.n+" − "+s.overlap.n+" = "+s.union.n+" 个。限额后少拦 "+guard.cleared_negatives+" 个正常账户，多漏 "+guard.additional_misses+" 个风险账户。</p>");
  set("limits",table(["比例","上限","固定","单选后合并","联合选择"],Object.entries(run.selection).map(([k,r])=>[k+"%",r.capacity,r.fixed,r.blocked?"无解":r.solo.n,r.blocked?"无解":r.joint.n]),1));
  const budget=d.budgets[parseInt(el("fraction").value,10)], quality=el("quality").value;
  set("review","<p>联合限额后 "+guard.n+" 个账户中复核 <b>"+budget.slots+"</b> 个。未复核时整窗损失为 "+guard.cost+"。</p>"+
    table(["方法","放回正常","误放风险","单次损失","条件均值"],Object.entries(methods).map(([key,name])=>{
      const x=budget.results[key][quality];return [name,x.rescued,x.leaked,x.cost,x.mean_cost.toFixed(2)]
    }),3));
}
const samples=["stable","shift"].map(k=>data.replication[k].summary);
set("repeat",table(["新窗口","稳定","变化"],[
  ["关系 AP 提高",...samples.map(x=>x.graph_better+" / "+x.windows)],
  ["原联合规则超限",...samples.map(x=>x.overflow+" / "+x.windows)],
  ["固定规则已超限",...samples.map(x=>(x.windows-x.feasible)+" / "+x.windows)],
  ...[["限额联合 − 固定","guard_minus_fixed"],["价值 − 低风险","normal_value_minus_lowest"],["证据失效后，同一对照","stress_value_minus_lowest"]].map(([name,k])=>[name,...samples.map(x=>sign(x[k].mean_per_1000))])
])+'<p class="hint">损失仅在容量可行的 '+samples.map(x=>x.feasible).join(" 和 ")+" 个窗口计算。前一项按复核前损失比较，后两项按复核后的条件均值比较。</p>");
const rec=data.runs[0].recovery;
const rules={status_only:"只看标记",dedupe_only:"接收端去重",verified:"完整核对"};
set("receipt","<p>独立重放种子 "+data.primary_seed+" 的稳定窗口，按价值选取 "+rec.items+" 个账户。交付前后名单摘要 <code>"+rec.ids_sha256.slice(0,16)+"…</code>。</p>"+
 table(["恢复方法","符合预期","重复入队","错误报成成功"],Object.entries(rules).map(([k,n])=>{
 const x=rec.summary[k];return [n,x.passed+" / "+x.total,x.duplicate_cases,x.false_successes]}),2));
const cases={repeat:"正常重跑",lost_ack:"响应丢失",lost_local_receipt:"本地回执丢失",damaged_file:"文件损坏",changed_policy:"阈值改变",changed_ids:"名单改变",changed_version:"版本改变",receiver_receipt_mismatch:"接收端回执异常",receiver_payload_mismatch:"接收端清单异常"};
const actions={verified:"核实",repaired:"修复",blocked:"拒绝",retried:"重试",skipped:"跳过"};
set("cases",table(["场景",...Object.values(rules)],Object.entries(cases).map(([k,n])=>[n,...Object.keys(rules).map(m=>{
 const r=rec.trials[k][m];return actions[r.action]+(r.passed?" ✓":" ×")})])));
document.querySelectorAll("select").forEach(s=>s.addEventListener("change",show));
el("download").onclick=()=>{
 const link=document.createElement("a");
 link.href=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:"application/json"}));
 link.download="review-study.json";link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000);
};
show();
</script></body></html>
'''
