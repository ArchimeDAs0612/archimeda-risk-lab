# 阿基米达风险决策实验室 · 当前检查点与唯一主要待办

## 选择窗延迟标签敏感性（2026-12-20）

从 `b0d349b` 的合成存档复算三组联合选择。主种子首次失去保证的额外延迟为 551，填零首次改判为 559。运行 `python -W error scripts/review_delay_audit.py artifacts/rc1/review-study/result.json`，对照[专题中的边界和反例](studies/review-study.md)。仅检验延迟对选择的影响，保留原存档、依赖和后续研究方向。

## 共享设备与复核预算存档复核（2026-12-19）

在 `949b123` 的独立副本上复现原始 JSON 和页面，新增 `python -W error -m risklab.review_verify artifacts/rc1/review-study`。反例将关联门槛改为 0 并重算摘要、同步页面，保留旧结果，原校验通过，新校验明确拒绝。见[反例与复现](studies/review-study.md)。实验定义与保存结果不变。发布状态由同提交 CI 和 Pages 来源清单核实，下一项研究沿用下方待办。

## 关系基线与复核预算（2026-12-19）

从已审阅起点 `80ee1ce` 延续关系图基线，完成[共享设备与复核预算](studies/review-study.md)和[故障恢复](studies/review-recovery.md)的本地复算。研究入口为 `risklab.review_study`，冻结输入、策略和逐批记录见[保存结果](artifacts/rc1/review-study/result.json)。保留 12% 无解、晚窗超限、固定规则超限整批阻断与证据失效反例。复核分配和 SQLite 工具均限于合成环境。无新增依赖、升版或调度。

恢复先核对[同提交 CI](https://github.com/ArchimeDAs0612/archimeda-risk-lab/actions/workflows/check.yml)及 [Pages 来源](https://archimedas0612.github.io/archimeda-risk-lab/site-provenance.json)中的 commit 与资产摘要。后续研究优先检验复核可靠性估计偏差、逐笔到达下的动态配额，保留此前行为长窗和知识消费验收待办。本人独立练习仍待完成。

## 本轮研究交接（2026-11-22）

上轮公开起点为 `fa0f875`。本轮三个独立合成实验已在本地从固定输入运行。观察机制和选模用三个种子，时序模型含同计数打乱及机制反转，规则证据含版本回放与缺测。各项目的精确结果和重跑命令由[专题目录](studies/README.md)索引。依赖沿用既有锁文件。个人知识同步和面试材料留在私有工作区。

可恢复位置是本分支已提交的源码、测试和三个 result.json。检查 release candidate、同提交 CI 和 Pages 来源后完成公开验收。实际远程结果以 [CI 记录](https://github.com/ArchimeDAs0612/archimeda-risk-lab/actions/workflows/check.yml)为准。后续优先检验独立主体/时间切分下的账户关系图基线，再扩大行为历史长度；真实模型调用与远端知识消费分别验收。

## 历史增量研究窗口（2026-10-18）

状态：本轮适用研发已完成并公开验收；交付文档收尾；主执行入口为当前原生 Goal，唯一写入者为本聊天。原 Goal 查询为空后建立本轮 Goal。此前徽章维护已完成，以下历史段落中的“未授权研究”由用户本轮附件明确授权覆盖。

- T0：2026-10-18 02:11:00 +08:00；D：2026-10-18 10:11:00 +08:00；最终交付窗口：09:26起。恢复沿用此绝对截止时间。
- 额度工具实读37%使用、重置Unix1792673491；重置晚于8小时窗口，未消费重置额度。
- 有效公开基线：main `3f54762f45ee5c69d48d75b6abd4f175eff1bfa8`（PR15），同SHA研究CI/质量CI/Scorecard成功；匿名仓库、Pages及来源SHA9项核验通过。本轮起点e437816保留历史。
- 当前分支：docs/deep-research-delivery；唯一写入者仍为本聊天，历史未跟踪文件保留；自动续跑未启用。此前135/138测试属第一批记录，第二批148项行为测试本地通过，仍需远程CI与干净复现。
- 已公开运行：UCI30,000信用记录、21组模型、完整Pattern/校准失败、随机审计×延迟IPW训练与策略反转、字段CAS幂等/缓存失效。原始信用数据与逐行预测留在runs。
- 第二批已实际运行待公开：三个独立模拟滚动最终窗、用户隔离监控（未干预特征误报13.75%，条件反转Brier检出6.25%）；新种子IPW归一化与结果相关延迟失败；JSON子字段真实向量与父禁用；独立SQL窗口参考与非法时间类型修复；300/1500/6000行有界剖析与优化输出一致。
- 新发现与修复：时间文本/时区导致底层TypeError已改结构化拒绝；简化规则不继承原叶支持；字段循环重复排序/摘要已优化。最终标签反转端到端测试已通过，第二批148项测试全部通过；首次测试夹具浮点CSV往返改变特征哈希，已改整数夹具保持同一划分，未改研究数据或降低断言。
- 失败记录：macOS沙箱无法查询物理核时-Werror拒绝继续，公开命令显式OMP_NUM_THREADS=1/LOKY_MAX_CPU_COUNT=1限制资源；数值警告仍保留为错误。监控和IPW负结果不通过调最终数据修饰。
- PR16已合入main `afb037984ab8f04e69fd2a4b15d06f4cc8184d27`。150项行为测试与同PR头研究/质量CI及Sonar新增代码门槛通过；新克隆/新虚拟环境重建六入口、50项研究核对一致，源码外安装包结果一致，AP故障注入正确失败。报告见docs/PUBLICATION_DEEP_RESEARCH.md；真实复现收据在artifacts/rc1/resource-study/clean-reproduction.json。
- 完成依据：main `afb0379`的匿名仓库、研究CI、Pages与来源SHA九项均实际通过，收据artifacts/rc1/resource-study/publication-research.json记录确认时刻。六个主任务中真实LLM因条件缺失BLOCKED，已完成授权的确定性替代；适用扩展A—E均有运行证据。
- 研究无剩余待执行项；当前仅完成PR17文档收尾并核验其最终main/Pages，不重训、不启新研究。本轮交付后正常停止，长期Lab使命继续。以后新研究须新授权，不能使用本轮剩余窗口自行扩项。
- 真实LLM调用：BLOCKED，没有已授权可用于工程内调用的模型API/本地模型渠道，不将当前助手订阅等同API预算。确定性工具与对抗评估有真实证据；没有付费、外部授权、屏幕控制或新版本。

## 上次已完成的徽章维护（历史证据）

长期使命：持续进行。当前授权范围：用户要求取得已筛选的公开验证标识；2026-10-17夜间明确允许后台浏览器操作作为本次例外，仅隐藏页面，不控制桌面、窗口或鼠标键盘；推进Codecov覆盖率、Sonar质量门槛、GitHub构建来源证明、OpenSSF Passing补证和Zenodo存档。保留同一工程，不新增算法研究、付费服务或调度。

## 当前状态与有效基线

- 上次正式交付：main `1e1c47dbb6c7b9e9f7ba9dd15c3ac672bb9ba9bb`，[同提交CI成功](https://github.com/ArchimeDAs0612/archimeda-risk-lab/actions/runs/38935285957)，[公开仓库](https://github.com/ArchimeDAs0612/archimeda-risk-lab)与[静态Demo](https://archimedas0612.github.io/archimeda-risk-lab/)可访问。原公开收据保留为历史，不把旧绿色CI当本提交验收。
- 当前交付：官方OpenSSF Scorecard首次真实评估4.5/10、18项检查，官方运行和公开API均验证；[原始证据与逐项不足](docs/PUBLICATION_ASSESSMENTS.md)及README官方动态徽章已接入。私密漏洞报告已启用，贡献/安全说明及Best Practices草案已公开。核心研究资产不变。
- 本提交的正式接受条件：相关测试、安全/许可、远程内容、同SHA CI和Pages来源一致。最新验收事实以[GitHub main检查](https://github.com/ArchimeDAs0612/archimeda-risk-lab/actions/workflows/check.yml?query=branch%3Amain)及在线`site-provenance.json`为准；本文件不预先宣称未来CI成功。
- 核心有效产物及验证：[结果](docs/RC1_RESULTS.md)、[方法](docs/RC1_METHODS.md)、[研究验证](docs/RC1_VERIFICATION.json)、[干净环境复现](docs/RC1_REPRODUCTION.json)、[公开克隆复现](docs/PUBLICATION_REPRODUCTION.json)。本次不改训练、配置、模型、预测、标签或失败结果，不重新训练。
- 历史V0.2和私有阶段记录保留，不再作为当前状态副本。自动续跑任务仍暂停，自动写入式续跑未启用；本次不新建Goal或绝对截止时间，不重置旧任务时间。

## 验证与当前下一动作

此前实际通过：114项行为测试、保存证据33项核验及475项独立复算。此次对应检查为公开候选/链接/品牌识别、行为测试、增量安全审查和更名后仓库身份/Pages来源一致；实际同提交CI为最终验收来源。研究产物及核心算法相对有效基线无变化，未重训有效实验；依赖未变，原许可与干净环境复现继续有效。

Best Practices项目15545已真实保存76%，公开JSON确认updated_at=2026-10-16T18:43:24.110Z，static_analysis_fixed=?及新的Sonar证据说明持久化。此前63%与78%重新分析提议是历史；Save (and continue) 🤖重新分析会回填仓库旧草案，普通Submit (and exit)才保留此次修正，仓库草案已同步。本人安全知识继续未知，没有Passing。
公开新增基线d8848a2753423c266bce93764c89d4f47bd8d3a4已通过原研究两环境验收。Quality evidence的measurement/provenance实际成功；签名wheel在本地独立验证源码SHA、身份和runner，安装后9577行预测、8465行保存对照误差0，证据见PUBLICATION_PROVENANCE.json。Codecov首次因未接入失败；用户确认启用后重跑上传成功，但平台仅识别9/19模块，已定位XML路径问题并本地修复，已经在bf545e0baf1b43f2a291a1f510cb0d339235b0ea的官方API核验complete、19模块/1748语句全量匹配，平台81.4%；与纯行86.61%统计口径不同。新增防漏测试后共119项通过，全包行覆盖86.61%、分支74.75%。12项LOW subprocess提示保留，新增/漂移/中高发现阻断。原始d8848a2报告作为历史基线，不冒充未来提交结果。

Codecov首页及来源证明已在main 1e1c47dbb6c7b9e9f7ba9dd15c3ac672bb9ba9bb完成公开验收。此次后台浏览器例外范围已获用户明确授权，不接管桌面/屏幕。Sonar入口点击、单Lab安装范围收窄、Free组织创建分别获得用户精确批准；已创建Free组织archimedas0612并启动自动扫描。首次扫描真实绑定1e1c47d：65项安全发现待复核、131项维护发现、门槛NONE/Not computed；第二次main扫描绑定cec86f6，默认新增代码门槛OK且官方SVG返回passed，首页接入真实徽章，整体安全E及65项发现仍未复核。未改变规则/排除/接受问题换绿；原始证据PUBLICATION_SONAR.json。没有新Sonar令牌，原CI扫描job仍关闭。

Zenodo记录23423965已正式公开，版本DOI 10.5281/zenodo.23423965实际解析HTTP200到公开记录；匿名API state=done、submitted=true。经用户精确批准清理失败ZIP空条目并重传，工具调用异常耗时12552.37秒，完成后服务端13646112字节、MD5 f610d5535a3809e47c8f01496b8e0090与本地一致；最终Publish另获明确批准。tar.xz SHA256 fe91186f964020e08469ba4f230980709c4d19fb66aaf89b5f42d8dd7ba2d3ee，361文件已逐项匹配原审查ZIP和d8848a2源快照。独立匿名完整下载受网络限制45秒超时，仅719496字节，不宣称完整下载SHA复算成功。已公开官方DOI徽章及精确快照引用，核心实验未修改或重训。

当前下一动作：完成此维护提交的GitHub CI、远程首页及Pages来源核验。没有剩余Zenodo上传/发布授权阻塞。OpenSSF仍76%、本人安全知识未知；Sonar整体E及65项发现未审查，自动分析版本/测试分类警告仍保留。后续安全复核与本人知识验收不靠DOI或新增代码门槛冒称完成。自动续跑仍暂停，不新增调度、算法研究、Goal或版本。

## 尚未授权启动的研究待办

| 优先级 | 待研究问题 | 当前证据缺口与验收方向 |
| --- | --- | --- |
| 高 | 自动评估发现的工程安全缺口 | Scorecard已保存真实低分；后续可独立补分支保护、应用静态分析、依赖更新和发布证明，不伪造独立审核/贡献或定时扩项 |
| 高 | 选择性标签下训练与模型选择 | 已有识别边界，没有纠偏训练；预登记缺失机制、基线、误差和独立评价，零概率缺失保留不可识别结论 |
| 高 | 滚动时间验证与获准外部数据 | 当前后续窗与同机制种子不是外部域泛化；先核实许可，再盲测、记录漂移和失效 |
| 高 | 稳定Pattern选择 | 当前训练重发现Jaccard为0；改进训练内稳定选择，冻结后独立评价，不重挑已看过最终窗 |
| 中 | 校准、阈值与业务约束 | 当前有排序指标及假设策略成本，没有真实业务效用或完整校准研究；新增独立校准/阈值评价 |
| 中 | 真正LLM工具调用及评估 | 当前确定性工具已运行；缺少获授权模型环境，需实际调用、错误/注入评估与费用边界，不能借规则脚本宣称LLM |
| 中 | 治理审核身份与真实监控 | 已有版本/禁用/失效传播；没有认证审核身份和生产监控，需新接口授权与可测试威胁模型 |

上述是研究方向，不是已交付功能或运行中的任务。平台表单已由用户保存并完成公开核验，当前没有保存阻塞；未来LLM/外部数据须先具备合法输入和明确授权。

## 本人掌握

[专题练习](studies/README.md)与[五分钟路线](docs/INTERVIEW_GUIDE.md)提供独立解释、修改和反例验证。本人完成记录尚未提供，不能标记已掌握。工程验收与本人能力验收分开。
