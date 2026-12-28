# 原子验证记录：逐项证据索引

本页是公开的脱敏索引摘要，不是原始证据，也不替代验收判决。计划以 [清单](QUALIFICATION-CASE-MATRIX.md) 为准。当前只回填已逐项复核的变体；旧模块还有未复核候选。**一行 PASS 只适用于表内变体，不能标记整条要求或整族通过。**

For the current incremental machine-readable links, see [the variant witness index](../scenarios/qualification-variant-witnesses.json). The module inventory tracks registered cases, not qualified variants or the remaining G2 work. Use `python scenarios/qualification_evidence.py --check --atom D02.02` to look up shared runs. Unlisted tuples are not a qualification verdict; they may have evidence in the baseline crosswalk or earlier sections below.

## 已复核

| 用例 | 原子要求 | 本次变体与独立判据 | 原生 Linux x64 | 原生 Windows x64 |
|---|---|---|---|---|
| case-d06-01 | D06.01 | 延迟外键约束只在 SQLite COMMIT 生效；实际业务处理器执行一次；不把语句失败或进程崩溃冒充为此变体 | PASS | PASS |
| case-d06-02 | D06.02 | 同一 COMMIT 失败：独立 SQL 验证 Started 和 outbox 还在，audit 未出现成功；客户端未收到成功终态；同实例后续合法提交成功 | PASS | PASS |

复核模块：`terminal_deferred_commit_failure`，2026-12-16 05:36 北京。两端所选用例的源码指纹一致；固定源码候选 `ab9780cb1f42c665a1dec819b45ff2c82da157d9`，不是正式发布包。运行目录、原始轨迹及内部路径不公开。

| 原生平台 | Kernel SHA-256 | Python SDK wheel SHA-256 |
|---|---|---|
| Linux x64 | `950d478b5eb852e714e80cb51d4e9c4106c6532fd670a048d8828cb0f2288517` | `700f30247dadb7c5b5d2cdea2fcc1d0db70c56e075bc71959654df393dd0f5f3` |
| Windows x64 | `524a5648e8eb47b5e3beac8d8a3b8dcebe65248964b8d502b12f1d7028f93055` | `8a0370a1211f30da5f72ae110847354a1dfd0a5d90b5b63106fde6642f99de7d` |

## 下一批差额

- D06.01/02：审查并复用已有 DELETE/live、DELETE/outbox、audit INSERT 三个模块；原先 Linux-only 的平台限制与宿主退出方法单独核对，再决定哪些可在 Windows 原生补证。验证前不创建重复模块。
- D06.01/03：区别 COMMIT 失败、COMMIT 前宿主异常退出、COMMIT 后终态可追溯。上述成果没有覆盖崩溃窗口或后置回执。

## 第 53 批：终态事务三种语句失败

用例 `case-d06-01` / `case-d06-02` 的分项复测，测试源码提交 `67f72532cb6297978cce54990b4cf5bf95ee06a6`，Linux 与 Windows 源指纹和测试树一致，固定候选仍是上表制品。

| 原子要求 | 实际切点 | 独立判据 | 原生 Linux | 原生 Windows |
|---|---|---|---|---|
| D06.01 / D06.02 | DELETE live 的 SQL 语句中止 | Started / outbox 保留，audit 无成功，源不获成功；解除故障后恢复无重放 | PASS | PASS |
| D06.01 / D06.02 | DELETE outbox 的 SQL 语句中止 | 同一请求没有半删除或成功终态；后续合法请求完成 | PASS | PASS |
| D06.01 / D06.02 | INSERT audit 的 SQL 语句中止 | 独立执行一次；账本事务回滚；旧成功保留，恢复后无残留 | PASS | PASS |

语句中止已被观测后才终止实验台自己的内核进程，Linux 用 SIGKILL，Windows 用 TerminateProcess。这个恢复步骤不证明故障发生在 COMMIT 前后；D06.03 及提交时刻的崩溃取证仍未覆盖。

## 第 54 批：Received / Started 的 UPDATE 拒绝

测试源码 `2f6e0318a9e8c10055ed5b248fc6e1f2fa25d957`，两端源码指纹和测试树一致；候选制品同上。复用现有两个模块，覆盖下列局部证据，不把同一个语句故障当作发布前后全部切点。

| 原子要求 | 变体 | 原生 Linux | 原生 Windows |
|---|---|---|---|
| D04.01 / D04.03 | Received 的 SQLite UPDATE 中止：持久状态留在 Sent、无成功审计、outbox 保留；重启终态失败/结果未知 | PASS | PASS |
| D04.01 / D04.03 | Started 的 SQLite UPDATE 中止：持久状态留在 Received、无成功审计、outbox 保留；重启终态失败/结果未知 | PASS | PASS |

同代际后续合法请求能成功，重启后旧请求不重做。本测试没有阻断真实 handler 已经开始执行的可能性；两端分别使用 SIGKILL 和 TerminateProcess 作故障解除后的恢复步骤。D04.02 的完整阶段发布顺序与 COMMIT 两侧中断仍待校准。

## 第 55 批：启动恢复的两种语句失败

测试源码 `58056c4b3b414c7ba0497fd6c7d71e517d85bb52`，固定候选与两端用例指纹一致。使用隔离实验台已有两个用例，均先观察真实 Started 和待投行，再终止自己的测试内核。

| 原子要求 | 实际变体 | 原生 Linux | 原生 Windows |
|---|---|---|---|
| D09.01 / D09.03 | 恢复事务 INSERT audit 中止；独立读回与失败前一致，撤销故障后正常启动，不重做旧任务 | PASS | PASS |
| D09.01 / D09.03 | 恢复事务 DELETE outbox 中止；无半恢复，撤销故障后两次启动均只有一条原请求失败审计，无残留投递 | PASS | PASS |

所测是指定 SQL 语句失败，不是在恢复事务内部再次终止进程。D09.02 的二次强杀及 COMMIT 假设未验。初次制造在途任务的实验进程退出在 Linux 用 SIGKILL，在 Windows 用 TerminateProcess。

## 第 56 批：Durable admission 的 outbox INSERT 拒绝

复用 `outbox_write_failure`，原生 Linux x64 和 Windows x64 各 PASS。固定候选 `ab9780cb1f42c665a1dec819b45ff2c82da157d9`；测试源 `5397a072f8bf5e38726509ec95eb99d531cd42fc`，两端源树 `260568e4073cb43d68258e2dd49867f37745e981`，七项测试及依赖指纹相同。

| 原子要求 | 本次实测范围 |
|---|---|
| D01.01 | CP02 outbox INSERT 前 SQL ABORT：验证故障标记确实返回。未覆盖 begin、独立账本写失败、索引写及 COMMIT 两侧。 |
| D01.02 | 失败后没有残留 live/outbox 行，Echo 审计与故障前相同。未独立核对索引项或崩溃后恢复。 |
| D01.03 | CLI 最终返回 execution_failed，并且 handler 进入次数为零；删除触发器后，同一实例新请求正常。未采集完整回执流，不能证明没有短暂发布 Sent。 |

证据键为 `(manifest_sha256, results_sha256)`，保留原始证据于实验环境：

- Linux：`07fb8c1cb5a56c282608abdb22e1cb52626fc37522746e73f995576f69e6e433` / `6c1900f34bc14dbd93c7f884bd24c290a2114cfe5fc21f9f97cdad3ff3ab4c97`
- Windows：`1b8fba11747cf609c7fdba0f50cd861d995092fa42c773fc741676cb1f56cb35` / `a145de1a2914b4d15f19869866d2c498aef8fce0b93cf162c2aa879c5aa3866c`

## 第 57 批：仅源断开，不撤销已交付的目标请求

现有 `source_disconnect` 在原生 Linux x64、Windows x64 使用固定候选各 PASS。测试源 `a88b8f1e574e351a9653ee03054f33d66e9146f8`，两端源树 `2efcf7ea701259c3281a62218dd4c4e063a17462` 与七项源指纹一致。

同一对证据复用给 C09.01 和 D02.02：等目标进入且账本已持久化 Started，再摘掉源域并确认其路由消失。开闸前目标账本和待投递记录不变、无副作用；开闸后目标只执行一次，原消息 ID 终态审计唯一为 Completed，并清空本条 live/outbox。源 CLI 非零退出，不假定它收到回执。未覆盖 D02.01 的内核退出切点或 C09 全族，不将两条映射计为两次测试。

证据键 `(manifest_sha256, results_sha256)`：

- Linux：`88eac037a07f429245a293e06b00f002000951c6a4d4073dd89d4ae14b01c1fd` / `050650fbde01237b7b3c38f8aa440af1374a865f452ff747beed55004d2eb233`
- Windows：`e4defa1d039a94dd533d01e51ac5651faa36bce11c55a73f1b1e620815c4dc95` / `b51161779b47c9c3b4d403376db69267c1b76d9601a4f36f450dde3f55bbfa5f`

## 第 58 批：Started 强制退出后，两次重启保留终态审计

复用 `crash`，原生 Linux x64（SIGKILL）和 Windows x64（TerminateProcess）各 PASS。测试提交 `73b866b0b0ed3b1760632b391cb766297af8e254`，两端测试源树 `6ed6409d0a33ba0264a6846fe5d25eea389fc34a` 与十项源指纹一致，候选不变。

| 原子要求 | 双平台实测范围 |
|---|---|
| D08.01 | 独立记录看见目标处理器进入，按同一消息 ID 查到 Started 与真实 outbox 行，再强制终止实验内核。 |
| D08.02 | 第一次、第二次重启分别验证旧 outbox 已清、旧处理器进入总计一次、新请求能完成。 |
| D08.04 | 旧已完成消息原始审计状态与载荷在两次重启均不变；旧在途消息第一次被审计为 execution_failed / unknown，第二次原样保留。 |
| D05.02 | 仅覆盖处理器已进入、等候期间内核退出的恢复归因及无重新进入；没有独立业务副作用记录。 |

未模拟 D08.03 的半残孤立投递，不把已完成的正常审计保留当作 CP06/CP07 提交边界或历史公开接口验证。

证据键 `(manifest_sha256, results_sha256)`：

- Linux：`432ba2b552c21280d5f457abb5be5aec14558def88e3fb5ff12a4fa522cee1fb` / `5099281563ba9387a5713e81ecfddb5d95f9e90ac1648ac67e8f4ba55631e5cf`
- Windows：`a2dd88b2b937c62b510717a6b6b3365832ae819f7b319945992e5a6d20be106f` / `8621da6b0c7068a44b6a8616f424128928ed49b12f2785f75d5f5aabb3545464`

## 第 60 批：清除已有终态审计的孤立投递（D08.03）

原生 Linux x64、Windows x64 各 PASS。实际测试提交 `15f810b2af7549ad9bcc36c523ccc53323cf35f5`，两端测试源树 `a9f5872358de072f32f0f545d2e3389124f74f17` 及八项源码指纹一致，候选不变。

捕获本次实验真实请求的原始 outbox 行；请求成功且终态审计落盘后停机，仅向隔离实验库回填该条原始行。重启前独立查询确认「有成功 audit、无 live、有一条 outbox」；启动后、挂接新域前已清掉该行。旧成功审计载荷不变，旧处理器及独立副作用各只有一次；同名新代际仅执行新请求。回填只构造可控存储状态，不证明真实进程崩溃能制造该状态。

证据键 `(manifest_sha256, results_sha256)`：

- Linux：`a8698b89a6fe7fde8a2553cf26912441932c9448297df61e89bdff7c66190b6b` / `c669a06a20f732e73b72762f8fc1cb0051939f9cc3fba6a2e4ffe7153e6c6631`
- Windows：`36b03190d82bd8eb4f5e0d54d126f5bfa39ac6cb3e6e7e86608c26d6b31b7b09` / `0c805034277597cca7e5473bfa7be1ba81db9bf2676d48d34414a36a9d7725c7`

## 第 61 批：目标在业务副作用三处退出（D05）

原生 Linux x64、Windows x64 各通过三个变体。固定候选不变；测试提交 `9e918d38d8e6b3ab33dffee3ad7afc38e338ba07`，两端测试源树 `c63bb60339bbc54f077ca4b03b6f25215b4e6b06` 及源指纹一致。

| 原子要求 | 实测范围 |
|---|---|
| D05.01 | Started 和 outbox 落盘后，分别在副作用前、两步副作用之间、两步完成但未回包时开闸；仅实验目标进程自行退出。 |
| D05.02 | 独立文件分别读到零步、一步、两步；同 ID 的 CLI 与持久审计均明确失败、执行结果未知，不根据文件把请求冒认成功。 |
| D05.03 | 同名新目标仅接收新 ID，旧请求只进入一次，旧副作用文件和终态审计均不变，没有旧待投递。 |

第三个变体的“完成”是合成业务的两次持久写入，不是内核提交；第二个是业务步骤之间，不是单次物理写途中。未验证内核退出、断电或其他业务实现。

证据键 `(manifest_sha256, results_sha256)`：

- Linux：`623337414a3781689f27491cc7a430e9acde9c179fe55f27dad6b38de7112da8` / `3f06acac9ae3de1d09cfb0a33a43ed51fda0c1fe7b58bf4e0dd6c98206760924`
- Windows：`2f2439ea88ce7fdc1d6ce639cc435344dc81a8276abb4454e31967089a84b18b` / `73a3951b662de7c65fd9053fba77da9fa79b09386fb3556298b435a93d3f2f05`

## 第 62 批：实验内核在同样三个业务切点退出（D05）

原生 Linux x64（SIGKILL）、Windows x64（TerminateProcess）各通过三个变体。实际测试提交 `9b4a2d0ce8d5bff634a4c52da461585c234cb89a`，两端测试源树 `9b1d27ce1c7a8ead6dd7383f187a849d79474786` 及源指纹相同；固定候选不变。

D05.01/.02 复用第 61 批的独立副作用记录和三个切点改为终止实验内核，目标仍被门控且未回包。旧调用非零退出；启动恢复后权威审计归因为 kernel_restarted_with_inflight_delivery、执行结果未知，不把传输失败当作已收到业务回执。D05.03 检查同名目标重新挂接只接到新 ID，原有独立副作用字节和终态审计均不变，旧 live/outbox 清理。强制终止的是实验进程，不是宿主断电或内核 COMMIT 切点。

证据键 `(manifest_sha256, results_sha256)`：

- Linux：`b9b27af37c82501a92eedf0835d86577b51f5dae8e8b182aa5735c780a5a1c04` / `0634f4150dd482733a2ec34046eb6f753d7450114cd5939d58154396232d69aa`
- Windows：`ed6adacbf8a94259561f64cd2d5d9080a404ebbb505284bdcdc48a6099d41f28` / `f2460f78112e20dadc3ece3aac7bfd0b5632ddde544e303f47b85f4f0a316c16`

## 第 63 批：日志历史的独立行数边界（H05.01）

原生 Linux x64、Windows x64 正式复测各 PASS。测试提交 `dd8bb2d4384affa61ba96bac3fd42427cece134c`，两端测试源树 `ccc8d963db1bb8e39ff260d140862e7271bf682d` 和源码指纹一致，候选不变。保留首次失败：测试把错误类别误当成内层错误码；更正断言以匹配公开的参数拒绝行为，不修改产品。

实际写入 2003 条短日志，独立 SQLite 证实每条已导入。首页和带排他 before_id 的页各查 0、1、2000、2001：0 返回 contract_invalid / invalid_log_query，1 返回一条，2000 与 2001 均返回 2000 条。续页按独立 SQL 的降序 ID 逐条核对，未重复或漏掉边界；最大 SDK 页的紧凑 JSON 约 0.5 MB，明显未触及 2 MiB，不能把本批当作字节门槛验收。

证据键 `(manifest_sha256, results_sha256)`：

- Linux：`089ed388ccdc6d28424cd07a04722469e9f46e4599baf03f31c5a8b9088a5401` / `72126eef2b97c0821ece635a0ad8a98c73708287fc33505a3868814d4078d6be`
- Windows：`49e92b16dac3c6deb8976aa073004b99d438a516ca7670735104d9e079ba8f53` / `5173ac438487a6d9836a74f839c0a6e1491adde08be3230e7163971ac77723bb`

## 第 64 批：观察历史淘汰与权威业务结果分离（H14.04）

原生 Linux x64、Windows x64 均 PASS，固定候选 ab9780cb。实际测试提交 `68c9ab6c70a41604ee605da62c8816f7a6659468`，源码树 `9b8d7adfaf8d3ccb62b7473a1ca88f7cc0db4986`，两端用例源指纹一致。

旧业务调用先查到四阶段；随后完成 2600 次真实业务调用，跨越 10000 个观察事件 ID 后，同一个旧消息用 limit=1000 查询明确得到空窗口，最近的新消息仍能查到完整四阶段。独立核对旧业务审计全行不变、旧和新各执行一次。空窗和完整窗引发的观察查询终态只携带 count={0,4}，不复制结果，也没有形成业务审计。这里只验了 Python SDK 的历史淘汰，不代表实时订阅队列饱和或吞吐量验收。

证据对 `(manifest_sha256, results_sha256)`：

- Linux：`df807e7589167530a0847a38dd2d78aaa98b1fe7ac97f94eddee4e22c4e9acbf` / `91c3ccda5136b3d21f5b7d2c7348a2dd5a890580defad56c5d964045c7b9358d`
- Windows：`b6bbc69c988424b60c002157e2555c00782a1d41340545800c4d8ed1668049fd` / `076673aabbc678e7eb677f88bd7725260de4c3143b0d135411b1186e1e90c173`

## 第 65 批：滚动退役只清理旧代际进度（H06.05）

原生 Linux x64 和 Windows x64 均 PASS，固定候选 ab9780cb，实际测试提交 `c325770469818c7e5a0ba62a068cd5b322142267` / tree `10ff8f5b3664c7cf347cbfd4eec42192126b39b7`，两端用例源指纹一致。首次测试依赖在短暂退役窗内完成多次命令，未建立重叠切点；双端原始 FAIL 都留存，不作产品判定。

复测显式门控新代际的启动回调。放行前，公开进度查询确证同一域旧、新代际的两个不同 key 和独立域对照条目同时存在；退役后只有旧条目消失，新代际和独立域条目逐字段不变。独立 SQLite 核对这些进度未写入持久日志。本批不证明同 key 的代际隔离，也不把进度状态当作业务结果。

证据对 `(manifest_sha256, results_sha256)`：

- Linux：`9b4d94da90a8869af8052f5e70483c196985fd195f69837f16b329da2b335ced` / `74982310343add79583efcd88a344f65bab283ea805bfa874338a5a9ed75c356`
- Windows：`0558d0eeaac9f4f97f88e189bdb5695cdb3a8e325aaf8f67147901ca8884a2ad` / `fff4289eb829707855b14d8954c2521008b244f46e7d2c2342499d2367c370fa`

## 第 66 批：非法进度不更改活动表（H06.01／H06.02）

原生 Linux x64 与 Windows x64 均 PASS，固定候选 ab9780cb。实测提交 `6fa4880d1f9815ef9766710a5fc1675e75987a10` / tree `84d29b9465f8c69454b3251806577596c7327a47`；两端测试源码指纹一致。

通过 Python SDK 先建立两个域同 key 的活动条目。一个域分别上报未知字符串、空字符串和整数状态，同时带 `done=true`、`waiting=true` 和不同进度比例；每次在任何后续有效更新前，逐字段对照两个原始活动条目均未变化。随后见到同一来源的有效取消事件，只移除该域条目；低流量订阅样本中三条非法记录均未出现，独立 SQLite 核对进度未写入持久日志。另有四种显式状态和仅用 `done=true` 的正对照：显式 running/completed 分别覆盖与 done 冲突，终态保留 frac 并按契约归一化。业务夹具回执只证明夹具执行，不是日志受理回执；订阅流仍允许丢事件，不以未收到事件单独判定拒绝。

证据对 `(manifest_sha256, results_sha256)`：

- Linux：`4cceb1256237318c4384a77bf4c27b4ffef5dea59e2ee17132b948451bbe6bb1` / `6e5bda0b7015ea6d1a16a023cf90bdaa6b5bc9be758cfba22ee7b1a9847055c9`
- Windows：`2f26b7fa743805801cebce5323b2dfa171b8c5ffbf0542983fb259b792db45fe` / `e6fc1f5658d8fe43ccf8a349d0535f53f0a817db61ee5303e800e8a61f4a5c00`

## 第 67 批：进度终态不等于业务结果（H06.06）

原生 Linux x64 与 Windows x64 均 PASS，固定候选 ab9780cb。实测提交 `42f47a906bfef49083d45173ec4b9410731216dd` / tree `7d5b7d0862985760dd8a2406688f57d8a3d11406`；两端八个测试源码指纹一致。

两端各跑两次门控请求。先确认进行中事件确实出现在实时订阅与活动快照；释放第一道门后，明确收到 `completed` 或 `failed` 进度，活动记录已移除，但按同一消息 ID 独立查询 SQLite，业务仍在 `started`，没有终态审计，调用也未结束。释放业务门后，`completed` 进度对应业务拒绝、`failed` 进度对应业务成功；公开回执与同一 ID 的唯一持久审计在状态和载荷上都一致。独立检查没有进度条目进入持久日志。此用例验证两套事实的边界，不把订阅当账本或进度当成功。

证据对 `(manifest_sha256, results_sha256)`：

- Linux：`39c4a1ddd51e6f298685ccd74c0c8a227cfe4ef527d5aea04e8600e172f478b9` / `f379e40d1175e38afe3a3b70511b1420f66087b7381749734d397a2f61575595`
- Windows：`83dd362695c2ba59320dd00ec0e0035f29d7803a7289d5f0af591d127664436b` / `7945123a49d00b46415e3039447316d9ecc263a71e3a5cbaf8ce10dc4357a4d4`

## 第 68 批：四类系统订阅逐流取消、恢复（H07.01）

原生 Linux x64 与 Windows x64 均 PASS，固定候选 ab9780cb。实测提交 `0ba012709186789f1ceb61a0daa04e18fad88a36` / tree `2df5ccbf3b94ccdc6b321a8937e42133a90b5ae3`；两端六个测试源码指纹一致。

对先注册回调、后订阅和先订阅、后注册回调两种起始顺序，分别逐个取消日志、通知、遥测、观察订阅。每次被取消的流在观测窗口内不向该客户端交付，另三流仍交付，另一个客户端四流齐全；恢复订阅后两端再次收到四流。保留旧的四流同时取消／恢复对照。每个平台另核对 76 次同名真实业务请求的四阶段、唯一执行和持久成功审计。这里只索引 16 个 H07.01 元组，不把混合流量算作 H07.02，也不宣称验证断线回收或高负载。

证据对 `(manifest_sha256, results_sha256)`：

- Linux：`0b0db16c85f4cf507cc2245c5d8615df6534872be8bead7766b06e3c4a0746cf` / `0421ea53769bd90cda92d1499b15e1d05a94fa9fae2c318bd541119027e57250`
- Windows：`6c39403afae1fcc77229a827e7bb9c9658e7fd0d8d0837601f2ac7634b824129` / `5b26729bd4723ea327dc53aadbde402a7d78437fa4cbf38126cc5607b64792d9`

## 第 69 批：系统推送不产生业务回执（H07.02）

原生 Linux x64 与 Windows x64 均 PASS，固定候选 ab9780cb。实测提交 `c6d7b25c1e068905bf2918c7bbcce48a56bafb86` / tree `9453d1ba5078056bd0891d0839ce5b967727df1d`；两端八个源码指纹一致。

在专用订阅域的同一连接上，用两次独立真实业务调用夹住观测窗口：前次收到 Completed 后，外部发布域驱动四类系统流；确认专用域收到八条带标记的系统回调，再发起后一次真实调用。前次 Completed 与后次 Sent 之间的回调记录恰有这八条系统回调，零回执。前后两次各见完整真实业务四阶段，且独立查证各自审计成功。观察流由其他域执行的业务触发，不把那条业务当作观察方的业务回执。证据限于已观察的连接与窗口，不代表传输无丢失或断线回收。

证据对 `(manifest_sha256, results_sha256)`：

- Linux：`71f40c51cda7b8b8a5339aad0836bded9708d20995cc967463ff513edbcbdea1` / `43904c238ab0a8a699c06f3166e18d9325506cc06416765c9be4b8051254628f`
- Windows：`931fc62ae11e21d6bc95c170e003a1078057ff8482f7bc5ab8c73d10adba5bbb` / `e4ace0e7ddf3961f69fdb55b02664ccbe0013e8ec22af60bacedd215d9d0ec67`

## 第 70 批：同名业务仍按公开契约完整执行（H07.03）

原生 Linux x64 和 Windows x64 均 PASS，固定候选 ab9780cb。实测提交 `282871aa039973e8dfc93f0219a162aab79492bd` / tree `8844e70ff6b1be28c44b6ff5821b79cee1abce62`；两端八个源码指纹一致。

显式注册与四类系统事件同名的业务类型，在订阅窗口前后各发送四笔真实调用。每笔核对原始 SDK 回执四阶段、消息/逻辑 ID 与序号、目标、最终载荷、业务处理器恰执行一次，以及唯一持久审计的类型、结果和 `durable` 策略；完结后无活动记录和待投递行。策略由固定候选对自定义业务类型的公开默认规则决定，不是 SDK 逐请求覆盖。窗口依然有八条系统回调、零业务回执，不为第 69 批重复计算同一要求。

证据对 `(manifest_sha256, results_sha256)`：

- Linux：`e72de0bce32e18948b11a910a5b095eb1d99ae070ae03fae73e48b6334c2dd1c` / `45aab757524daf9da5936565bc12a83c9dff72d667bede290adea5623380a982`
- Windows：`007087f447ddf7f539126006958200f44d33de9249979c1e21960248f2745f6a` / `f895fff00a7ac926d33b7229a5aae19f0de513affcafc1d56d130dadeb394d00`

## 第 71 批：Python SDK 等待、遗忘与结果槽清理（L03.01–.03）

原生 Linux x64 与 Windows x64 均 PASS，固定候选 ab9780cb。实测提交 `ab65ed42b2f79b46d3679d407f6a94299196bd92` / tree `d7a50ead49c3a20574cbee00dfe055bf0f0be1be`；两端测试源码指纹一致。

每个平台执行八个门控请求。分别核验 request 和手动 send/wait 的成功与业务拒绝；两个并行等待者都获取同一结果；等待时显式遗忘报 result_in_use；本地超时不取消请求，保留已知 ID，重等获得真实结果；无等待者时显式遗忘只清本地槽，目标仍完成并留审计。消费成功或失败、以及显式遗忘后，公开 SDK 结果计数均回到 0，再等原 ID 都报 unknown_message。独立核对八次目标各执行一次、每个 ID 唯一审计且无活动／待投递残留。不覆盖连接关闭后的清理或其他 SDK。

证据对 `(manifest_sha256, results_sha256)`：

- Linux：`4f5d89ca86a85b02a17e6eb53149c5316308f2c09394ed454e1ca8690eb15d86` / `d0d9baf3e51275db360e708e1d3a53cf8ad04e8dad3c99e552c0eb81a6df3411`
- Windows：`c1ff84f290ceef7956ee6e882ae605c6f2fa801c3d21406f8d1070b3ce484c69` / `0594f5ef23f79ded143ab97ef4fe98ab87935d365bb986c61cac818671d9f11a`

## 第 72 批：已获 ID 后停止本地等待不取消业务（L02.01、L06.02–.03）

原生 Linux x64 与 Windows x64 均 PASS，固定候选 ab9780cb。实测提交 `7293d89fc6c258affe644b6d94a0cc0bae8e59ab` / tree `42adde720898e9a9c37a7ddcd99a5f294a276b40`；两端测试源码指纹一致。

两端各运行十一例，其中三例有独立的停止等待切点。request 超时或取消后释放自有结果槽，再等原 ID 返回 unknown_message；手动 send 后取消等待则保留结果槽，按同一 ID 继续等待拿到最终结果。三例在放开目标前均从 SQLite 独立看到 Started、恰好一行待投递且尚无终态审计，之后各执行一次并留下唯一终态；request 超时后业务成功、request 被取消后业务拒绝，两者都不由本地结果替代。保留手动短超时后按原 ID 重等正对照；不是故障重启，也未覆盖未取得 ID 或任何默认时限。

证据对 `(manifest_sha256, results_sha256)`：

- Linux：`fb2c2e1a372588e71836cebc3362deacbf8cad9e561b48b54a35d8da6868044f` / `c303a1f1a4cd0223691617960511340fc6517ff95fa72744c4acb21a4051ca6b`
- Windows：`102116d00c64b0c7059e135a97201d85b0a76682d591a19b43c5491b543feea0` / `f6f9be0955633f75c75ccc3f3723b354c3706ccd45632b13ca31ccc4961cc5af`

## 第 73 批：两域四个内核托管 TCP 入口（K01.01–.02）

原生 Linux x64 与 Windows x64 均 PASS，固定候选 ab9780cb。实测提交 `430f645b1398c2a9ecd1b3b48018ab588518213b` / tree `3183fd885aeafa8095386403040732aa3a380b5b`；两端测试源码指纹一致。

两个独立业务域各声明两个仅绑定 127.0.0.1 的服务入口。每端做 16 次服务入口连接和 16 次内部环回正对照，所有调用按字节返回各自的负载；后端上报实际接受连接的域名、绑定名、套接字地址和端口，客户端记录真实 peer，逐项对照独立 QueryDomainAssembly 的入口及当前后端映射。八个端点均不重合。只验证本机路径，不验证局域网可达性或滚动切换。初始实验夹具未注册处理器，被候选按契约拒绝而得 INFRA_ERROR，另修正拓扑读取应为 Active；保留原始两端结果，只改夹具。

证据对 `(manifest_sha256, results_sha256)`：

- Linux：`ff561f1cf29e6d2122ded4b3ef6c76827d744f6caec0708872cd6934163387c3` / `5bdc2c98197608e2dfc9d7b067fb990cfbe0bab99ef6951da94215c0e1371b02`
- Windows：`edbcdb1a7bbdb167da77339001101ba5a4b348ff27594e85345ce41f6c38ca7e` / `c1adb545aa7bdae29f958bb3dba597c88333ca392b95de536987ecc3d4cdb980`

## 第 74 批：应用 Ready 前不转发托管端口（K01.03）

原生 Linux x64 与 Windows x64 均 PASS，固定候选 ab9780cb。实测提交 `2f0387a1c0799e663991880fc13c7cc93b873b5b` / tree `e19e72d4d519531e7204edd80ba44bb0feab2259`，两端源码指纹一致。

应用启动钩子先绑定两个真实内部 TCP 端点，两端均验证可以直连，随后卡在门控上尚未声明 Ready。QueryDomainAssembly 内 IPC 注册都已显示 Active，但托管端口映射为空，服务入口均未返回业务数据（Linux EOF，Windows 连接重置）。打开门后观察到同一进程代际的真实映射，两个新 TCP 连接分别到正确后端。初测把 IPC Active 当作托管端口已 Ready，双端保留 FAIL；复测还发现 Windows 在 attach 命令返回时快照仍空，保留该 FAIL，最终通过公开拓扑确认转发实际生效后才验证新连接。没有修改产品，不把命令返回当成端口已切换或全端口原子切换的证据。

证据对 `(manifest_sha256, results_sha256)`：

- Linux：`5f1c354c53d55da2a52f62e5e0524abee0f7fd184276444832befb6a69340b72` / `5f9ff48d4759a526d5ad3bb6aed90aa9111525bd31ca21d78a8506494d1d49a5`
- Windows：`e4a797029a862c3f8b83b4cdef197c3366efaf2a0bdb31a9b40c6b2fb6b63f94` / `b75b91eb9c6b64390ad4b064f5a7c5ae4996286e6cf92ce7aa2f751b1140583d`

## Batch 75: managed TCP connection identity during rolling update (K03.01/.03)

Native Linux x64 and Windows x64 PASS on frozen candidate `ab9780cb`. Test commit `a40aa8f2fa7dd982cc3d621399eccf584429cd7d`, tree `1e7be90c7c957811e8a826103654dbcc5169f7c3`; all six test-source digests match across hosts.

Two real loopback listeners, six fresh public connections and two original persistent sockets per platform. Before and during the held-Ready update, both kinds of client reach the old generation. During the hold, both new backends already independently answer on their private loopback bindings while public topology remains old. Once the replacement topology is observed, fresh sockets reach the new generation; the same original sockets still exchange distinct byte payloads with the same two old backend accept IDs. This does not measure the drain timeout, failed update behavior, LAN reachability or cross-port atomic switching.

Evidence pair (manifest SHA-256, results SHA-256):

- Linux: `6a88d52ce92d70027c76d10273045fa6a0c21294c54da3c6ffe378708592a995` / `eab4cce96838642153cd9b57f4682f8a7e18ab80be8d49ad8ed018e3be46a794`
- Windows: `2cc52366303c236fe96cc8442ef33a3bf0aedbf513922f4885da60d658aa6c59` / `ef8c2c8188f6a4c6cf1f8f275a6526cff6b3f8022c40b9159ea795f11eb0461d`

## Batch 76: managed TCP drain budget (K03.02)

Native Linux x64 and Windows x64 PASS on the same frozen candidate. Test `8951b80a0dbef2223c12d9828295dda371b252e6`, tree `679c7900bae1165250249cc3857ddb46ffec90d1`; seven case-source digests match. The fixed candidate's public port-bindings contract documents a 30-second old-backend drain budget. On each host the original two accepted sockets still returned their old-generation IDs and exact payloads at 29.005 seconds while fresh sockets reached the replacement. The original sockets, intentionally held open on the client, returned EOF at 30.029/30.030 seconds on Linux and 30.038/30.038 seconds on Windows; new connections still worked at both public listeners after the EOFs.

Elapsed time is relative to Ready gate release, not a claimed internal timestamp. The update reply bracketed retirement enqueue within 10 ms of that release on both hosts. The check allows up to three seconds of observer/monitor/transport delay on top of the documented budget; observed EOFs did not need most of that allowance. This is bounded evidence around the drain deadline, not a hard real-time guarantee or an assertion of simultaneous two-port cutoff.

- Linux: `c4d1b637a3bb087fd0e8c117202c4453eedd437864f1928caf819f5440b79012` / `9546869e5429ed84140b107b0f34edfb51b618b98bc0591de441a045076bd47c`
- Windows: `adf08da708ca7be95920ee7556e3aee47a6b051817c23322b2fcdfca81677834` / `82c9245950c07a2c63ef608336275ca3a60d4c16003d5de637e0dbb2a7b21c04`

## Batch 77: candidate exit before managed TCP publication (K04.01–.03)

Native Linux x64 and Windows x64 PASS on the frozen candidate. Test `4dab66dbaa2ab450093378c6d8bafb59233083bb`, tree `82f1e38b763a293e4a9d2dd31cfb9755d14f9859`; seven case-source digests match. The candidate answered at both real private loopback bindings, then was told to exit without releasing its Ready gate. The update was rejected during readiness validation. Both public listeners retained their old mappings, PID and instance; new sockets and the same two existing sockets exchanged exact bytes with the old backend before, during and after rejection. Both candidate listeners subsequently explicitly refused connections. This is pre-switch rejection, not rollback after a partial ingress switch or proof of atomicity across ports.

Initial commit `6478b925fb5a232252f8cd26e24352036f2dcf69` passed Linux but produced an infrastructure error on Windows at the one-second connection-refusal probe. The retry retained the requirement for actual refusal, gave the platform time to report it and did not count a timeout as refusal. Both initial results are retained privately; no product change.

- Linux: `15ee2168f77076425790d7ba05b8659d04898216c9bbb5944db1c8ab96c30af2` / `d8ce27b51db38360a844fd89d3bd01ee8e9cb7064ce10c3bf8f35c75cbc5ff4a`
- Windows: `df7370d211e9356a37ae67d6a6d831f6ff12b897bf9aba7178f3d461251e8a3f` / `3342f73b154a65a00629ef953e8b9da8b1d3f7325af58a2f7a487f3d2808cd70`

## Batch 78: managed TCP ownership during domain stop, restart and detach (K06.01–.04)

Native Linux x64 and Windows x64 PASS on frozen candidate `ab9780cb`. Test `bc07e0c0f1f91f54a2edaa38d1e16aaff8b6fe7a`, tree `716b0643bb6ea71254a9606ebbd4feb8074767ee`; seven case-source digests match. After explicit stop, topology had no active backend, both listeners accepted TCP handshakes but then returned no application bytes (Linux EOF; Windows reset), and a competing bind was refused for each port. Restart from the stopped state established a different instance; fresh TCP echoed exact bytes from the two mapped backend sockets. After detach, an independent listener actually bound each public endpoint and exchanged bytes. After it released both, a different domain attached on those same ports and handled new TCP connections. Whole-kernel exit was not exercised.

The initial attempt `29e4ddf19e34059ac516e3c1e78a4ff01d5fa575` recorded FAIL on both hosts at fixture startup, before any lifecycle operation: the first call targeted an inspector before its handler was registered. Both failures were retained; the fixture now waits for both public helper registrations. No product change.

- Linux: `0911ace863e4b1fe7c28e375786c7ea20c3c0262b5d0c10469ce5687bd255f1f` / `5b4b9867d43e19accc9e2aed4e9165ce94237d94b04c21e6cb65c6bb047f78b9`
- Windows: `101d1b0592c62736312fd8ffb0e68ae7d650028468a98268c94b9087056f6a88` / `dd9c8563087fea32164da59a65038f669f8e578516bdaa0a98c0f7a7b3211bea`

## Batch 79: managed TCP port reuse after abrupt kernel exit (K06.01/.03)

Native Linux x64 and Windows x64 PASS on frozen candidate `ab9780cb`. Test `41c2bc4e6ac60eca13fb6c5a0bc0d67b0af6cacd`, tree `dd723a526337bdd43195fed0a351a9d3140d54d8`; nine case-source digests match. Before exit, fresh calls reached both actual loopback backends and echoed exact bytes. No domain was detached. After confirmed exit of the test's own kernel (Linux SIGKILL, Windows TerminateProcess), independent listeners bound both public endpoints, accepted fresh connections, and exchanged bytes in both directions. This does not assert graceful shutdown, old-socket continuity, a timing limit, or full process-tree cleanup. The prior stop/restart/detach case was also rerun successfully on both hosts after reuse of the independent bind helper; its historical witness is unchanged.

- Linux: `c0cfa645b9cffff85f5d09f2c0fdaef827d044bc2bd0db393cd23b970f4bb7e8` / `55d743dcdce769843ad794e3d755e70018ec4584eabb1c7312f432165ff2aa2c`
- Windows: `1bc6f12150a196c9e3337299f83208886567c180a8c940ddd2499db4e0554b4a` / `d9d2d09d84c39dd8d25878cadcf2ae831b17a16f3f7ed866945ce0c620321cc5`

## Batch 80: synchronous Python callback exceptions on real log events (L07.01/.03)

Native Linux x64 and Windows x64 PASS on the frozen candidate. Test `42fbb27fbbddfc05195b511482d3313cc8285c6c`, tree `68e0c7f25e8aca114c42088bc4d205cbf2e62e72`; seven case-source digests match. At each host, the subject's first registered callback deliberately raised on two of five observed structured logs; the second still received the identical event payload once in each case. Two logs sent while the subject subscription was canceled reached only the independent peer; resubscribing restored new event delivery without replay of those two in this run. Successful business calls, the peer's seven events, and seven distinct SQLite history records provide independent controls. The observation concerns synchronous Python log callbacks only; no asynchronous exception, callback retry, general replay or delivery guarantee is inferred.

- Linux: `4e3c747f8d4e52fc89bd6e772877e48474f263552212c39f8ec1ecaea7ce2d4f` / `a64a2da584049099692e3005bf84b31d5aecb2d1402e6921618fd2a03c05e4be`
- Windows: `c8ed49ca45c07be3e2c4a0cf9389cdbf74aa0310d836a53f1c5cc717a6b919fc` / `f9e0df6a519d16d1dfd7e918a01c0fc138ba204dcee2a1bbf297f85de95c29eb`

## Batch 81: slow synchronous Python callback (L07.01/.03)

Native Linux x64 and Windows x64 PASS on the frozen candidate. Test commit 4c12e963c5c99b20897c61f426fbda6df8f91e1b (Windows), 4d37748bd0d0017bca4cbe33261eec757139c607 (Linux patch application), tree 72b1dad4d0c9c8b05103ec677bb786fe33b4b087. Seven case-source digests match. An actual synchronous callback acknowledged entry and then waited for a test-owned file gate, without yielding to its SDK event loop. While gated, an independent subscriber received the same event and a subsequent event, and the producer handled another successful business call. Release let the blocked callback finish once and the subject caught up in order. Canceling the subscription excluded one newly emitted event on the subject but not the control; resubscribing restored new delivery. Five distinct SQLite log rows independently corroborated the sends. This is not evidence of progress inside the blocked SDK, async callback behavior, high-load capacity, callback retry or guaranteed replay.

- Linux: `19f49b3ebe674af990ad6aaa3756cc4fb530a04ae8ac961d8f7e10f112dc7063` / `f43edf86c1ec0bd055f216285c12998adb9bfb09cc60a81aea2447af02c00315`
- Windows: `faf4ffd72d1e7a2fbdc05bf96fced1aa64dc435336f9a5a832312f89ea37d9db` / `b4f510956cd7e1d859620e9fbad86c86a8566327b230bbf6f7040f564e7f3d28`

## Batch 82: new Python SDK submissions after normal shutdown (L05.02/.04)

Native Linux x64 and Windows x64 PASS on the frozen candidate. Test `049d774b3046c505f0a8bd35db4e72e4c8459ee7` (Windows), `5137be76aa16c69533fe9cb61e4aa0294a90b322` (Linux patch application), shared tree `29b59d25d0f9e308a61a76064afbf21d496653c1`; seven case-source digests match. The subject completed a real request before the controller opened its normal-shutdown gate. In public `on_close`, both `send` and `request` returned local_backpressure with submitted=false and reason sdk closed, before the one-second per-call watchdog, without adding pending/result slots or reporting transport failure. After public discovery showed the subject unregistered, an independent caller completed a new request to the same target. Its independent execution log and the authoritative audit show exactly the two control calls with matching message IDs and no extra live request. No wire trace, interrupted waiter, EOF/transport fault, or non-Python SDK is claimed.

- Linux: `dcaa87272965bddbb84e70dd9ede0a74fa1e2950897fca3ebdd32f629757d07c` / `c1503cb00d67ae90d65bfc44850754b93730987bf4d01cfbffb1329d0b26cc37`
- Windows: `948c83967b9ca47d8395a7f84378c39567e5c4337d1340bc56b1e4d0ce28625e` / `66eb292eacbd1c192ce797f5d9f8e54faaeac82ecb9aebc046c186ee41629e9d`

## Batch 83: isolated Python wheel installation and README example (L08.01/.02)

Native Linux x64 and Windows x64 PASS on the frozen candidate. Test `dc269f20be7b8e16ed221fdc6129921d8b2229a0` (Windows), `20a7dcd606328f46e3692615ea2519b166f4604c` (Linux patch application), shared tree `01f317c4a1f328460fa1477d03df8d5d6ccab045`; seven case-source digests match. The controller checked the wheel digest before installing it offline into a fresh directory. An isolated Python invocation reported metadata version 0.0.9, verified import provenance, and matched the installed module bytes to that platform's wheel. Windows wheel module line endings were CRLF; normalizing them yielded the same Python source SHA-256 as Linux. The README example at candidate `ab9780cb` was verified by digest and run unchanged as its own domain with environment and site-package imports disabled. One real CreateOrder request returned the documented result, and independent SQLite queries found the order in the domain's storage and the matching successful durable receipt. The wheel metadata version does not label the frozen kernel a public release. Node, Rust, and mismatched-version startup/update are not covered.

- Linux: `5591be369371cea3a3b61dff99a30ea671d72535977446a85fd98da0c40ed36b` / `02f3e00220ae3b6b0f8165054eb1e964ffcfa3360b34911e42a9796b4575d886`
- Windows: `4a88bbdbb44b9884e16db5dfb687d12991ab5d4ebe64c04d0d38ad34ed64c522` / `6cc0d33079d65a8cc4837059f0a1639aebb660767b5f9fb4b7bc7019437dc8c2`

## Batch 84: isolated Node SDK archive installation and README example (L08.01/.02)

Native Linux x64 and Windows x64 PASS on the frozen candidate. Test `6cb9c7ce505519b4e8a6679881d0e82637b0e9fe` (Windows), `a70703ed49c3ce4ba138385d324c9f9b851b420f` (Linux patch application), shared tree `cde8fcf4274fa996852694dbcc9cc49f00bfde60`; seven case-source digests match. Both hosts installed the same candidate-source tgz (SHA-256 `79a405e29140d6f5e8dcc8ba0bb7c6fa029889a5f0fd9cb2be68c75bd9ebaad6`) in fresh local npm projects with offline mode and lifecycle scripts disabled. The probe verified version 0.0.9, actual local module resolution and byte equality with the archive. The unchanged candidate README order example ran against the real kernel: CreateOrder returned the documented result, and independent SQLite reads found exactly one business record and the successful durable audit record. Initial tree `449b7d37ded396ef2916412bc0d7144103e962a2` failed before domain startup on both hosts because npm refuses the same file as both user and global configuration; retained as INFRA_ERROR. The fixture retry separated those files, with no product changes. No registry artifact, Rust package, or mismatched-version compatibility is covered.

- Linux: `0717df1d45216e460e380e9b03ef8e1c32f2cb940e6c3d32366c0aa7d810da50` / `da82a0388d298d26149e0a692fae46a322a26b8e62af5e33ee0d919c29f47abd`
- Windows: `9e20794fcf358cf3ec1f3adfe8120d209f886315a0fb6ba4e5e1a20844168dcf` / `55a3c984974b350f4591d28e730aa4c2d30f8bb628d14387ddbca284df363f76`

## Batch 85: prebound request across rolling cutover (A05.03)

Native Linux x64 and Windows x64 PASS on the frozen candidate. Test `cc4a243590e1f1eee45561f9531f8627c41b93cd` (Windows), `53d45f8d8962e20de5b982ded2b52013be725cf1` (Linux patch application), shared tree `3ce63f515accc9c7bc269752078713c50c63c313`; seven source digests match. The existing B08 case was reused without changing its assertions. The held request reached durable Started before the update. Before candidate Ready, the new schema was rejected and a separate old-schema request succeeded. After Ready, the new handler executed and released the original request, which completed under the old schema and original message ID. Each of the three successful calls had its expected generation, a single effect, and its own durable terminal row. This maps only the prebound in-flight cutover variant: it does not establish retired endpoint revocation, duplicate attach behavior, or endpoint uniqueness.

- Linux: `ea61406c922290c98d0fed7fa40c791cbbbec7942c868e8c7644b49f0597bdcb` / `63587d4e23c06f7726108eee469de9790b6c3e0833863e45861b8a1d84034c15`
- Windows: `4d7348bac77f88457d214d474705e1869249df86e7353e120176a62102129b25` / `ffce2fa4fc1eb0b323da02f9193a025d2b82360a310573ab96f4480c142365af`

## Batch 86: valid duplicate attach preserves the original worker (A05.02)

Native Linux x64 and Windows x64 PASS on the frozen candidate. Test `e05bf3e029cac5280d6293e4f6aa507fcb2f98c3` (Windows), `1244436eab600851300d263571e28885919bd0ea` (Linux patch application), shared tree `a669e6123f922af88e8d9d569edd3ba819319208`; 8 case-source digests match. A legitimate same-name attach returned already_attached. The original PID remained the only listed worker and handled real calls before and after refusal. The duplicate candidate did not reach its instrumented entry point during the rejection or before the original detached. The exact same spec subsequently entered, registered and answered on its own once the name was free. An independent execution log and SQLite audit matched the three positive calls. This is a lifecycle observation, not a wire trace, endpoint identity comparison, or revocation test.

- Linux: `1974d277f7535f27a3245687137658516790999bc68ce506aa68fde04dc6257a` / `dcab57f4d8876b7e26c7f58dd910fc017f9ca545c478973027f24a9121903ccf`
- Windows: `decb340e74f5538b5c2aacbddb2bb7be5ec358205f9c1b1f5b90c5b949510bd6` / `a1d05f2181b141b40117b037a0564b75a501b427789cc0c918587742aa326dbf`

## Batch 87: Full handler discovery response budget (B10.03)

Native Linux x64 and Windows x64 PASS on the frozen candidate. Test `785999df9ece49d40f091792701d56e2debfed3a` (Windows), `86954dcb98f024127fd9a643bf1e64e48b57752b` (Linux patch application), shared tree `9af967827a972e54469bdf605e34dd855f01b707`; 6 case-source digests match. Four valid Python SDK domains each published a contract with one complete large example. Full business discovery admitted the two- and three-domain projections (conservative accounting 2,096,976 and 3,145,464 bytes, the latter 264 bytes below 3 MiB); no examples were truncated. The four-domain projection accounts for 4,193,952 bytes and returned handler_discovery_limit without a partial listing. The directory still listed all four routes, exact-target full discovery worked, and the selected handler answered a real call. These numbers are the candidate's conservative descriptor accounting, not measured wire lengths.

- Linux: `6e25e320bbd4e89468980ccdee3a2556569c421b6d1d064b464d20e34c85fc53` / `e67baed58535c4d0c900cc403ec8bc2c1e579175c433111289fae189c2b22220`
- Windows: `94891eb935aa1bbac91667b7a6303c5e69649780450ed0268a9649bede7cfa87` / `d19eb40e300ef38e5e0416b6a172d29b3cfb4f7c5ec6075809617f00999400df`

## Batch 88: Discovery during candidate startup and old-generation draining (B10.04)

Native Linux x64 and Windows x64 PASS on the frozen candidate. Test `21582db711db6ce937873a206d891a6435b610be` (Windows), `915075dbee91f068f3d2e0209d522a0445dc9f44` (Linux patch application), shared tree `79ff3c3008bd2d4a1dabe39bb478ddd212f12733`; 8 case-source digests match. With a registered candidate gated before Ready, the public Python SDK showed only the old active descriptor and schema. After the new handler answered, the old request was still held and durably Started; only the new active instance and schema were returned. The final active-only query returned the same new descriptor. In each phase, setting include_inactive did not reveal an implementation contract from another generation. The old request was then released and completed under its original contract. The first test tree b0448aa8547b3af78cf47f79b5f146a0074397ac recorded FAIL for the control-pipe path while the update was pending (Linux connection reset; Windows pipe unavailable; results digests Linux a06cd894b6388ffc17539ca4cc30286c28941f95499861a690b1d6f790eece80, Windows a8f339d622f7b85511a1ba902010a5bd4daccbffd35133f72ebf6d7850f17ebe). That observation is retained and is not a proven cause or a control-pipe pass. The retry uses the existing SDK discovery fixture and changes no product code.

- Linux: `c888f3c50b06d2c8619a32cd411e869a961236d7878aba2488958c76a8ab9b32` / `4ca12f68040f3a9aa1603ea3aaf137662e974bb5b30b46dcefecbeae50d51d60`
- Windows: `dd3f7edd0d49a4aec95b6e86fd89613b9001d1ce81390ef5f1e5dc2dbeab82cc` / `259346498d24fffc4c3bd07238d4015e21e70d53b9ef33595d1842cb67e399f5`

## Batch 89: Unrelated domain probes during a held business handler (E07.02/.03)

Native Linux x64 and Windows x64 PASS on the frozen candidate. Test `18488eaee1bb5fbf0d18bf4330f05a06db38176b` (Windows), `616a4863e383fc81bcd6791b2c15325cdc05f446` (Linux patch application), shared tree `c0f6f4f8b09fc7dd403bf047791617c2e5c1b78d`; 9 case-source digests match. A real request was durably Started and held by its fixture for at least 1.25 seconds. While still held, an unrelated worker remained discoverable, completed a business call, detached and reattached, and completed a new call after reattachment. Baseline and overlap probes were measured independently with a predefined 2-second envelope. The slowest overlapping probe (detach/reattach) took about 127 ms on Linux and 209 ms on Windows. File execution evidence and durable rows corroborated the peer calls; the held request completed once when released. This tests a cooperative long-running handler only, with no conclusion about synchronous blocking, CPU pressure, fault mixtures or production latency.

- Linux: `051a6aaf694c75bfae2225c9aeaca26a3d7b72bf9066bd27ea150042787f879c` / `d847e2ef873b802fb800f43bce055f387003260e655d91d015b02a696d2608cf`
- Windows: `1f5eb43e5a77897ee065c158d4a728c49727945ad650091201c21ce2e9d66508` / `1a5d3e98bd8d85e7e3ce567ba7411e3b3d2b6d7881db6d90ce92ff0064168de1`

## Batch 90: Live public binding changes are rejected without disturbing the old generation (K02.01)

Native Linux x64 and Windows x64 PASS on the frozen candidate. Test c7adf6848ac49531a5b68a38e1980fddf4103f3a (Windows), 73d490f8fe04af9c4f4e9b1a73b10569fbe1ac19 (Linux patch application), shared tree 048d62ff54a5a294d07ad529a8e0f2d100aa705f; 7 case-source digests match. Adding, removing, and changing a live public address each returned update_failed with the explicit binding-migration cause. The existing PID, instance and topology stayed the same; fresh and previously connected clients still exchanged exact bytes on both original ports, retaining the original socket identities for held streams. The proposed unused port refused a real connection before and after the changes. A positive rolling update with identical bindings subsequently switched new connections to the new PID and instance while existing streams still spoke to the old generation. Only live rolling add, remove and address change on IPv4 loopback. The legal unchanged-bindings control started a new generation. Does not cover invalid syntax, duplicate names, public-port conflicts or host binding migrations.

- Linux: `49a9b1d75ba93f29e15e3e926fe8c3659c6a5de1bd5776b074cb6dd6d5913629` / `97de525546fafdd15f16ed19420b99861d6433732a592dc96a62d9c1fc328ba4`
- Windows: `65b1baa8de4df76ff215e6aef69cf9cf07f2e5a9ac8c12b1834c7aa15a99dd95` / `75fe055a5b7fe79495ea30f1e2e15e0ef0ebc0fb9233dc59f0746da9a417ad80`

## Batch 91: Configured public endpoints are distinct from diagnostic backends (K02.02)

Native Linux x64 and Windows x64 PASS on the frozen candidate. Test d072c82a5f8f23370eb2b977993353eae1247259 (Windows), a9a090775df490f612635cb5cbd109e41fbf0f0c (Linux patch application), shared tree bf458c87bc23c4d7be4f62235b9b127642e16476; 6 case-source digests match. Two domains each expose two IPv4 loopback bindings. The saved configuration matches both the declared public addresses and the active managed service addresses exactly. None of the internal backend addresses appears in those service address fields. Independent real TCP probes confirm 16 public and 16 direct loopback backend connections, with distinct endpoint roles, correct backend identity, and exact binary echo. The internal address is present as diagnostic metadata and locally connectable on loopback. This distinguishes configured service and backend socket roles; it does not show access control or network reachability beyond loopback.

The initial test tree 4bbe2c982fadad5abedfd5fab6bd8b58ea5bf970 inspected the listener list immediately upon observing the Active process and failed its two-listener assertion on both platforms. The retry restores the existing wait for port publication before asserting both bindings; no product code changed. Initial result digests (Linux / Windows): 7c64e63d6bd6a07715aff847911efde7a4b84423079ec5adee7fbc51dc630fb1 / ee4984623408426e592d4adf4f71771e29f7244cb26cb35902151cef4d10a018.

- Linux: `d3504faa2691b2a58a93c5cf02b2dfa1cf55eb3161f8d657d5d9c0d6c2129352` / `d69fd3d9a19fae5fe26c53d85ac5ab4ec85356701d3cc8b1d2b49c1de7448fdb`
- Windows: `c318b352b5fcf75fe915154d2e4762bdf4443cba517733307713171b9beec003` / `16aa7599896dd786d5c46ac3faad7b2a4cf34a6ff88d2431854a6ca545869d87`

## Batch 92: Invalid attach configurations preserve the original TCP service (K02.01)

Native Linux x64 and Windows x64 PASS on the frozen candidate. Test 3348e0ff2ca6920d535fe2fd29355415ce0ba9fc (Windows), ce0a3c1062592f6495e8fd84f900ea1718023012 (Linux patch application), shared tree bb7dcdc980b762f75da84ed98899268675f5f7c7; 7 case-source digests match. A second domain's otherwise valid spec was varied once per request. Duplicate binding name, zero port and invalid IPv4 address returned the expected invalid_spec and validation/deserialization cause, with no challenger in the live domain list. The original domain's process and published port topology remained unchanged; each negative request was followed by successful exact binary TCP echo on both original service addresses. The same challenger's corrected spec subsequently attached and both domains' addresses and binary traffic were verified. Only duplicate names on distinct addresses, a zero public port, and one invalid IPv4 address at attach. Public address collisions and unrelated validation paths are not covered by this run.

- Linux: `7b93b177258c137067b487ecdb6adb9f98d36121d6a966b7fbac685ec1ea7ad8` / `3913bfdff9486679e241c08ed1ff292b7f2735b6918b1ad95d6be18f2591eb5a`
- Windows: `34a66946f556f0e7a88d4afcc9ca6f548dac67043872135f392444d730e3bb2d` / `6418c7bc799cd3f19395f639f8eb76382871cd42abbcecdccc10abb8fb0a3a14`

## Batch 93: Competing managed listener is rejected while the original still exchanges bytes (K02.01)

Native Linux x64 and Windows x64 PASS for the binding rejection criterion on the frozen candidate. Test f4628fc2433946bb7e6f7c397f250cf8f337e0d6 (Windows), a59bf2a03486d9faba8bb212f456bccf84ed4e1a (Linux patch application), shared tree 60dc5e46d0625fee7f956bc96a0b060f3972dfe7; 7 case-source digests match. The challenger requested the other lab domain's exact active IPv4 loopback address as its first managed binding. Attach returned spawn_failed; the newly appended local log independently recorded address-in-use (Linux 98, Windows 10048). The challenger remained faulted with no PID. The original process and topology were unchanged and both original public listeners echoed exact application bytes before and after the collision. Changing the challenger to its two unoccupied configured addresses let the same domain start and serve real TCP traffic. An exact IPv4 loopback address clash on the first candidate binding, not an overlap with a wildcard, IPv6, a partial multi-bind failure, or a test of automatically removing failed specs. The rejected domain is observable as faulted with no child PID.

The initial test tree c881744f7f744a395374ae214064d60af376fc4d failed on both platforms because it additionally required the rejected domain to be absent. That observation is retained: the domain is visible as faulted and the test does not claim absence. The retry checked the defined rejection/no-running-candidate criterion and the original application traffic; no product code changed. Initial result digests (Linux / Windows): 1a052939f143bf0f5c9a8b29381917f6f1cfd1c86c853d82f42f1eddaf827c6c / ad09a89b5fa637aa806a74f96c8658d9939c65e75ee36963616ef0beb94dc924.

- Linux: `fc29aaa0c12b49b731809c64e708effcb3cdc9a05f5c260d2578f489586d668e` / `f128e5efcdf7d523c9c15cf44e8492b6c2afe4e9324349d35bf198f44cf8d2f0`
- Windows: `057ebb78afef1f67f2c84c8945b71c5409e0f74da62b9b6e873679a00e019bcb` / `ba63d018e0518412f3d309a6a6ac38ba5619072420c8ddaa66384caa22d1a73c`

## Batch 94: Configured managed topology is not proof of a healthy TCP response (K05.04)

Native Linux x64 and Windows x64 PASS on the frozen candidate. Test f5c93245b8f987f0dcd5bfac28627ceed3cccae6 (Windows), c04e980c3a7711f5c2a0f5244da8ed5b81cd4547 (Linux patch application), shared tree 146a14987bbeb988bd7e15dea6486023d2018ca2; 6 case-source digests match. Both original managed listeners returned correct binary bytes before gating. The first listener accepted an exact test request, and the fixture recorded receipt but withheld its response. The observer's active instance, PID and configured target stayed unchanged; a fresh request on the second listener succeeded while the held first socket timed out after 250 ms without receiving a byte. When explicitly released, the held connection returned exact bytes and a new first-listener probe succeeded. One deliberately gated application response while the process and the second listener remain healthy. Not a relay failure, whole-process hang, monitoring SLA, or proof that the configured topology detects unhealthy application responses.

- Linux: `41d35a7cb6c6c5b58e845a31f983d5a8b9665c5352d642803c24e801171a137f` / `8ee46a64a8090d9d1726084db79641a36f856297854c42389240c36de824dfbe`
- Windows: `a42aff46319ace7e8962bf4ff78c7e0c38ec8cd924a0d7f3d52209758e2e6934` / `7ba977c026ba1640b44d9b608853610aef5f4769eea5f7b872c9ba7a305d6798`

## Batch 95: Owned relay exit preserves backend identity and restores service for new connections (K05.01/.02/.03)

Native Linux x64 and Windows x64 PASS on the frozen candidate. Test f661cdef5ce4f85f7ce8fc21b32d8679407b155d (Windows), 58cdd22cba95361f78327c69345c32e7fa333cfa (Linux patch application), shared tree 27fde7adc8674edc201c73d6050543f780101512; 7 case-source digests match. The terminated relay was a validated direct child of the running test kernel, matched to the exact executable and loopback address, and signaled through a native process handle (Linux pidfd/SIGKILL, Windows TerminateProcess). Independent process observation confirmed a different relay PID for the affected address and the same relay for the other address. The original backend's PID, instance and mapping remained unchanged. The established socket disconnected (Linux eof, Windows reset); a fresh connection then exchanged exact application bytes with the original backend inside the predeclared 8-second envelope (Linux 70.6 ms, Windows 102.4 ms, single observed samples). The other listener passed its fresh control. One deliberately terminated owned IPv4 relay with a healthy original backend. No multi-relay fault, retry-budget exhaustion, OS-network disturbance, reconnection of the old application session, or production availability SLA is established.

- Linux: `501c3bc32e8f38ed2f12f510212499c33d7d9fe9ed51bb81480e4371e5ce66cb` / `33bca39d766ad1f2ed2a50f5c0709e428b4378d9a487acdd14bf826c1fa2a7db`
- Windows: `725f03a22cb296e315ae803d047eb60ff15617ddf6f384ff24352fd30886cc3c` / `97b58e7432c1481e6eff0022667942defdac793073b74ec1638ce27a8965a7f4`

## Batch 96: Explicit CLI instance selection and isolation (K10.01)

Native Linux x64 and Windows x64 PASS on the frozen candidate. Test 28902f51f4356e0834b50e9d32749f9de9cca20a (Windows), b547352f128d17709cfbfe0a596215941450d09f (Linux patch application), shared tree cd05b05ff982916947930e757aa323f96b585b52; seven case-source digests match. Two running instances expose the same handler with distinct generation markers. The database and boot-config selectors direct the same valid envelope only to their respective instance, before and after checking three rejected selections. An unserved ledger path fails connection, malformed JSON fails configuration parsing, and a fresh unused control name fails connection while both real control endpoints answer. Execution logs and independent SQLite ledgers stay unchanged after each rejection and record exactly two completed calls per instance with four distinct IDs overall. No control mutation, access-scope failure, or concurrent update.

- Linux: `6a2d69866480d0b8ff9914a98383df99ef6a232f3cdd0d47e6d85cf9f7476188` / `182f2270a54c68d125ec719f4143101afc70a1b1878c2a938eb65362a8d3f7cf`
- Windows: `e1c5c7a9f5140fad54eb7b10c93959c4d76711d574d73e18ec868e1638b06572` / `ed5698a27310cc75edf1525c0779076cdfc0f4ae34035e18eac879f58b604134`

## Batch 97: Business lookup during a rolling update (K10.02)

Native Linux x64 and Windows x64 PASS on the frozen candidate, reusing the previously implemented rolling generation test rather than adding another module. Test 938d0036f2e4308a73c290ce26776eaeec9a1fbb (Windows), 26cf75a61e49f6b30688969d5b57ad44322f2089 (Linux patch application), shared tree f3aefad8b4ecf32600a27cba32c350a901e53a07; eight case-source digests match. With the new candidate blocked before Ready, the old business handler answers under its old contract and the new contract is rejected. Once the new generation becomes active, a new call completes under its new contract while the pre-bound old call remains Started, eventually completing under the old contract after release. Public SDK discovery agrees with the active business generation and the audit and side-effect evidence independently tie the three executions to their generation. Control-state lookup while updating is not covered.

- Linux: `880a74aa59ac4c886c3a67d689985cf2b525495c9f133a39e99679126a319f0b` / `fae98af7a23fb881dfc04509f666a5474d950b42aeed194fd6d08ccab434192c`
- Windows: `e0754c139bb854ae1240dd779bff33f298183eec435408bdc8d6e10824cf4b20` / `14322d490b423901d7290b7e922841661e8c89b2bbd2861e85bb700cb03e44c8`

## Batch 98: Owner-local replacement of a shared virtual filename (G04.03/.04)

Native Linux x64 and Windows x64 PASS on the frozen candidate. Test 0b13eb66538db28bf2a81ac3d25e930495bb6fbc (Windows), d2a5c576456fda28fc7a3bae3da3765b343b406f (Linux patch application), shared tree e7a4e2c9f6d8be16a9bf5f2d52cf8ae00b6c5cca; five case-source digests match. The reused G08 case starts two owners with distinct bytes at the same name. Only the sender overwrites its file, twice. After each close, current sender bytes yield the expected version-specific SHA-256; the receiver bytes, owner, virtual name and size remain unchanged. Each owner independently gets its metadata and lists exactly one current entry at that name; the nested cross-domain reference also resolves to the current sender file and leaves the receiver's local resolution unchanged. Sequential owner-local writes to one ordinary virtual filename. Not path normalization, API authorization, concurrent overwrite, or crash consistency.

- Linux: `056036fe0a2130af99d676fc85ed4877a59a8241f133ffe102d820c016c53e8f` / `eb40dfe377dadf7a124fa85617b83b0499410d23a1bd9e4263f7182ebbd0cc73`
- Windows: `b2d37b4335aed70477db77a35c11d4d5b0840b32d4254b4428fd5a52563649a9` / `9d2bbc1c3eb1746ff325c9cdfa48f094705d19810f91269ba6facc1c80f0b489`

## Batch 99: Public SDK object operations on a documented peer owner (G03.01)

Native Linux x64 and Windows x64 PASS on the frozen candidate. Test fddafc261b313cc81e5c3247c913ed3ca3720b9d (Windows), 89d364cac5d01793de09cb71f9c0cfc68e9f5a2e (Linux patch application), shared tree 4cd37498583917ac5767496fc9e18a75d6f86115; five case-source digests match. The receiving domain uses public SDK get/list with an explicit peer owner and sees the expected owner, name, and size. An independent inspection of the lab owner's object directory confirms the expected bytes before deletion and no physical object after the peer call returns deleted=true. Subsequent peer get returns object_not_found, peer list is empty, and repeat delete reports no deletion. The receiving domain's own object at the same virtual name still has its original hash, owner, and index entry. Only the documented SDK get, list and delete naming a known peer owner in an isolated fixture. No admission-boundary, nonowner writes, restart, or concurrent deletion.

- Linux: `8ae4dabcf3eb6be5a8d154f87d2fc67a7c62eb5af166c58461cf10eebccd0452` / `78b6a71ddbfa341ba1b383870c2102f0b8148f6ca2b66fff6783bc5907737d0e`
- Windows: `99bc9094a77cbefea0012751ba5ef8610f7b7ae9847a6eeef4b02630aab89f4b` / `69affe2741d3896b7365f6793dcc1ef148a3839f8b89c2a38d222039d28a3867`

## Batch 100: Ordinary virtual file names map to unique flat objects (G04.01)

Native Linux x64 and Windows x64 PASS on the frozen candidate. Test 33b0a4ace141142fc8f20a3efbd5acd9afb79a2b (Windows), 93daab6c9364637b8958e75c749c8a56aa3d7685 (Linux patch application), shared tree 3374e8aedef63c9ea84941a3b3513d8b80e041e6; seven case-source digests match. A plain, nested, and nested Unicode filename each preserve the submitted virtual name, owner, size, and expected readback digest. The SDK list and get agree with the independent read-only SQLite index and three distinct flat files containing the exact expected bytes. Only three simple literal names, including one Unicode component. No normalization equivalence, malformed path, or general Unicode/punctuation acceptance claim.

- Linux: `419acb081211624dc8520883aedcfe15c8c56d61c01c1ec0022075624d82a6e5` / `103ba58521b916b3641636a5769191df17bf26e0e4f4677f8a71dbba856fc5a4`
- Windows: `f27a81a5d9e73d47612cca0834676792be7f250dc5c05075bb207eaff335ad49` / `6b2f34177dab460af89edc5dba36b98a2a63f7acc7b3256555ce7b14801dfe63`

## Batch 101: Missing physical C4 file retains its index entry (G06.02/.03/.04)

Native Linux x64 and Windows x64 PASS on the frozen candidate. Test bc3336a9a3a7fb829113123f3113c435f14d4b82 (Windows), 168f18be88597e5ba9957e84818c0aacbc6778a9 (Linux patch application), shared tree 2077836734230c761bc88434d622aef07c664587; seven case-source digests match. One independently checked flat lab file is temporarily moved outside the lab object directory. The public SDK get fails with object_file_missing, the list still shows the virtual name, and the read-only index retains all three entries with their original identities. The two neighboring files are still readable with exact contents, and the directory has no unexpected artifacts. The test restores the original file, after which the SDK get and read return the original data and all indexed files reconcile. Single isolated physical-file absence and manual restoration of the original bytes. No automatic recovery, process restart, full volume, permissions, or other filesystem failure injection.

- Linux: `b1b831a91ae123faa55f5e76526bb7447255218f7e37c1e1ca454b3edf8ec0db` / `8a3ca57ee19c2682ff739f7db48483b5fc3b8d77c68a2acbf3309f48efb5252e`
- Windows: `924ae16302c6598750942bb6ea992eeab71e0c6904b3f2784c92c703a64fe648` / `d105f0fdac2c7324b78bfda457ccf857733be35c3443023917562434c54c4e2c`

## Batch 102: Domain detach and reattach preserves C4 objects (G07.01/.02)

Native Linux x64 and Windows x64 PASS on the frozen candidate. Test 44b0dff72737a29167846a43de18f399eb82bf8b (Windows), 5fbba8bae3341f52ca6c043216a4131250f45c35 (Linux patch application), shared tree 7d19ae9feee8a2988267fec262f93e41c734b4c9; seven case-source digests match. The original process exited, the domain and its routes disappeared, and a call while detached was rejected. The three flat files retained their exact bytes and original SQLite index rows. After attaching the same specification, a fresh domain process listed and read all three original objects through the public Python SDK without writing them again. A single explicit detach and attach of the same domain specification while the kernel remains up, on the same lab volume. No kernel restart, history cleanup, or long retention interval.

- Linux: `8776e84528c76589f62817cf2ea1c55b3dcd9643737c49b1205b2379e0136399` / `55b3f664cf384cbaf28446b6ba33887031991363f0a2a88d3b642b0b87f97d2f`
- Windows: `c88da1588e5b040feb905ddce04e6b849237a20de29bb5af4a75a6947808f2d9` / `ce8b26f594e3fb2b8c521710361e84ad9c09ff7f97ad2b30ece754195802ca4c`

## Batch 103: C4 objects survive replacement of the kernel process (G07.01)

Native Linux x64 and Windows x64 PASS on the frozen candidate. Test b852cdad4002952258a0f868cd0d06462ee8de6c (Windows), 41ad5c51a21b87d4fdbdba19e4d8217058b9ae2b (Linux patch application), shared tree 497146ad7fa47ef2c7431b3af7a17c92ce1b480d; twelve case-source digests match. After all three writes were acknowledged and the domain explicitly detached, the owned lab kernel was force-terminated (Linux SIGKILL, Windows TerminateProcess). A new kernel booted with no domains, using the same database and object root. Before and after the restart, direct file readback and SQLite snapshots agreed; after reattach, public Python SDK get and list returned the original three names and bytes without another write. The domain is explicitly detached before the kernel is force-terminated; the same lab paths and volume are reused. Not a graceful shutdown, crash during write or with an attached domain, power interruption, history cleanup, or time-based retention test.

- Linux: `fbb50d2748a3ac59abc71844b5577c2baa1a4c1affaf8fa2fb0d16630e03e500` / `9fb895275872a535c1704d807899cb9d9ebd38801d277372449a4760fcb72ea5`
- Windows: `7705abd17d166912a0c2577c73951545eb2bac5e59666d386b6e1f361b05cb58` / `0ed417a7951a2c4ea5d388ead3d5e15b0da1dd6de0dd667b82bb42d7310bde02`

## Batch 104: Flushed but unclosed staging stays unpublished after domain exit (G05.02/.04)

Native Linux x64 and Windows x64 PASS on the frozen candidate. Test f35e2c1c5a996e7991cea4b5de15608c6e159f34 (Windows), ad47267fffd97460496b3120a5f67651a11e48f6 (Linux patch application), shared tree c4ef5e9769d85bc9db5d613ae6ce0619165483c1; seven source digests match. A public Python VFS writer flushed 2,816 bytes and held its handle open. An independent file read confirmed the exact staging bytes before the fixture exited without running writer finalizers. A separate, continuously live domain saw object_not_found and listed only the closed positive control before and after exit. The same SQLite row and same flat positive-control file remained; the unclosed bytes stayed solely in staging. First attempts on both hosts were retained as infrastructure/fixture errors: the test incorrectly indexed the controller's tuple. The native retest used the ordinary response validator. One Python fixture self-exits without closing the staged file. The observed staging remainder is not public; no claim about delayed cleanup, write failure, index commit cutpoints, or kernel/power loss.

- Linux: `31975541a5c8e5e985b2e18a93f63e3626ee0a0652b664f30822bf029c2658a5` / `f8a83bc3190fe99659e31d624a963112ff3cd8168787673d000955f6c0d02867`
- Windows: `46ddf00f829ee139e5d96a2c3f038bfc763c9b20ac269fd6416513dd685d4526` / `63197e9585abca368cc6d8cec3e1ef4aef10473f6982c504e3153c5225a0ec28`

## Batch 105: A durably started business call survives native CLI exit (K09.01/.03)

Native Linux x64 and Windows x64 PASS on the frozen candidate. Test e1c705b417097a4d1c324bfc306e217ca129b91a (Windows), e561fff074a59a70e163dfa7aee674d665270ffa (Linux patch application), shared tree b9af15e4279ca93a7fa43a493b5edbdb980bddfb; eight source digests match. After independently witnessing handler entry, a Durable Started ledger row, and a retained outbox before side effect, the controller ends only its own blocked CLI process. The target remains registered and the ledger is unchanged while gated. After release, the original message has one recorded business effect and exactly one authoritative Completed audit row, with no live/outbox residual. A fresh authorized CLI call to the same target returns the contract payload under a distinct message ID and produces its own effect. Native CLI only. The business request is already durably Started and the target is held before its effect; only the lab CLI process is ended. No HTTP, other delivery policy, authentication or malformed envelope, pre-acceptance loss, or kernel/domain restart.

- Linux: `bf3967e4e718b8e085fbb5c99b009cf28d03ed42de5dbc1b73a2ef6ee02519dd` / `800e61d786886ef1d6a66c3ed66b46866c8b279cc6b8807e85ecff99bfd7ff9c`
- Windows: `df4789c69973adc6a4dfccfdac7cb397430e275d6a3b276fe8ce5dd5f496c2fb` / `1719c9e1370545a4ff3c3227d8571f4c773a932c751307b1e2982d0d8b999cd2`

## Batch 106: Python SDK sender and receiver agree on terminal delivery (L01.01/.02)

Native Linux x64 and Windows x64 PASS on the frozen candidate. Test a52bf87ea824a2f842710495b68acf3fc67ff690 (Windows), e5654895655519e32d3c89d4afccd6d1afb479bd (Linux patch application), shared tree 29414cae8235be460a44443234e8010bed9e0dba; six source digests match. The existing C01 case also witnesses L01: one Python SDK sender routes to one Python SDK handler under each of the three policies. The six routed cases correlate the sent, received, started and terminal receipts against the sender result and independent target entry/effect records. Each policy has a correct success payload and a distinct deliberate handler failure payload; only Durable leaves business audit. Three missing-target controls execute no handler and are not counted as handler failures. No fanout, other SDK languages, cross-language equivalence or claim about other releases.

- Linux: `5a1859fd34af1eb9c892f853d0e0a56ef104ba22de2185a5f4cf9ae368043ad9` / `1d8c2a95f1215d733dd10cd5ff7794f3d3463c3e13d365141652716b183d53b9`
- Windows: `27484b01c97ef02ed1b23ae88510a0f58a15e6c706c48a50252e981215100e97` / `f324d3594b89cbcb510c6614243009b1d36e8667467c874887a2e5478c710f64`

## Batch 107: Native CLI and Python SDK agree on contract rejections (K09.02)

Native Linux x64 and Windows x64 PASS on the frozen candidate. Test 5fbde24ba325b99d6b15312ec1b5b02b2c5bd6a0 (Windows), a44a397ba5c33ff20efcb48982a94eac43f52fba (Linux patch application), shared tree 5d5b91835be1c443c779ebb8f73f2040fa39b423; nine source digests match. Direct CLI and Python SDK produced identical terminal statuses and structured details for unknown target, unregistered type, invalid input and invalid handler output. Independent provider records showed zero entries for pre-dispatch rejections, one entry per adapter for invalid output, and one per adapter for the valid positive control. Distinct request IDs tied admitted calls to matching audit rows, and the independent effect log remained empty. The first run on both hosts reached the valid control but failed its fixture oracle, which expected only the nested scalar where the provider intentionally records the whole input object. Those attempts are retained; no product change was needed. The external adapter under test is CLI; Python SDK is the comparison path, not a claim about HTTP or another deployment profile. No authentication behavior or effect-then-invalid-result is asserted.

- Linux: `a28b6416963339f5845d857d46873f6d9a7436d5e1b479cf319a19bc45aa35ac` / `f2b5b4afea7a86761e32eaf949a39a329ad648764d4656539b70ae22d79ddf9c`
- Windows: `635b80cf86b86601ca34a0e6b453aa3ee92f4bb78f8b49574489cad4323bcdff` / `1ce0a109dd3d1983c77d2ae4f4684aeb615ce516a2f58de3df527ecf130c7f74`

## Batch 108: Native Python/Node SDK route and return correlation (L01.01)

Native Linux x64 and Windows x64 PASS on the frozen candidate. Windows test c9c68dd04dcf569dcb4f961c1fb6719db97c8f09; Linux patch application 99ca2aed4fd085b83ca9cb7268e6516417f9e982; shared tree e1bcef50a14552e32764ae19d68f2843b01f8264 and nine identical source digests. Python-to-Python and Node-to-Node serve as controls alongside Python-to-Node and Node-to-Python. Each pair used one successful single-target Durable call on each host. Sent ID, terminal receipt and independent receiver entry/effect records match, no other receiver executes, and each message has one matching completed audit with neither live nor outbox residue. Null, false, zero, and nested Unicode survive the round trip. The frozen Node entry digest is identical on both hosts (Node v22.22.1 Linux and v24.13.0 Windows). This is four of nine pairs; Rust pairs, fanout, failure equivalence, non-Durable and broad semantic normalization are not claimed.

- Linux: `ae28f65a7deaf369ffc60e2bb8ecf8e7c0188649c19689261b0124d41ff06da1` / `f92933ff16f23643aa5a05848c25c6f50949eb26f225cc2f03d28ec5de3a83f4`
- Windows: `2e12c128e3db2d56ea11160996b55a4bdbc72d45c14bb52d6a69a4672968654e` / `e6154badb16f59c0b04ef9ffa3ae1d588ec9d2fb0e3ed510116c1a954d58f08a`

## Batch 109: Five native routes involving the Rust SDK (L01.01)

Native Linux x64 and Windows x64 PASS. Tested commit 67fec934568ac2f13f2856013af4b1dae5fa01af (Windows), b29027591b9fb5cf79cd94cadc47e1c2b988cb37 (Linux), shared tree 3c84b91ee09bb55e348caf79ef85832acfbd443e; 11 source digests match for the Rust case and nine for the Python/Node regression case. Python-to-Rust, Node-to-Rust, Rust-to-Python, Rust-to-Node and Rust-to-Rust each passed one successful single-target Durable request per host. The caller's ID, returned payload, terminal audit, and exactly one entry and one effect at the intended receiver agree, with no live or outbox residue. Four Python/Node pairs reran cleanly against the shared oracle, so all nine pairings now have positive evidence. This is not a witness for fanout, failure, other policies or normalization across all wire semantics.

The Rust peers are lab binaries, not distribution artifacts. Both used SDK Git tree `dc07d5de4cafe1671b40d2c8f0573eaa63672ca9` from the frozen candidate and the same standalone offline-resolved dependency lock SHA-256 `03423590e5e95154adf7dc917c89f51ec685bebbf9a7480864375579cf3ccdfe`, seeded by candidate dependency pins. Native peer SHA-256: Linux `551741c80dec080d040f2a82ad11da951b7e98a618e29fab6b114d3be3ddd0ca`, Windows `f9e6ac7105e6927c6e99579027f001780636b7ff8230a91f30e8231199628109`.

- Linux: `78a9d305ba3371f66c5fa198b8c4d33db7baaef0fb543d25d44012fc224a28a1` / `f76c3298506d29846a1b1243847145f35ff2efe48201ee9a14f56b0aa2392940`
- Windows: `41d1ac8760cd2cf72de4630624620e9177831a3784899f15c8a8608bdadaec91` / `56c4ea4031292a45bb6c3a7dbcc716075f47ee31993b43aca908cd9b5ae506dc`

## Batch 110: Mixed two-target SDK fan-out for three policies (L01.02)

Native Linux x64 and Windows x64 PASS on the frozen candidate. Tested commit 76f1954e0801fa6a06c9882d90d28c4be143b748 on Windows and 8f9aa554fc4942bff74046ed20376dbb36cb47bd on Linux, shared tree adf4fe7b8ff5f719eafdafbeceaf1c9ead835aae, eight identical source digests. For each Durable, Volatile and Ephemeral fan-out, one Python SDK send uses two active compatible targets. The two child IDs differ but share a logical ID and sequence. Each separately traverses sent/received/started to its own result: one succeeds and produces the business effect, the other returns a handled rejection and produces no effect. Each handler enters once per policy. The two Durable children each retain matching audit; Volatile and Ephemeral do not. No child has remaining live/outbox state. This is not evidence of all-or-nothing behavior, absent/duplicate targets, scale, or other SDKs.

- Linux: `0d8bd39ca78ca292af0ebee090c626ac650c5da9ae3ca1181a19e494599ee7ed` / `9412ced1926d322d043afec400ca157bd2d243a95c06e3607f244b9ef98b3cb0`
- Windows: `0fbe2a62169c32e93b60a37403f118156b65ec00f2c89e37b2aadeca1c202a9c` / `db9706e52a8d82cf1dac064d36349a23ac368f672ee2da9f2373fb2016744a8a`

## Batch 111: Live control discovery under a real main-DB writer lock (E08.01, E08.02)

Native Linux x64 and Windows x64 PASS on the frozen candidate. Test dee08e19a2978c15e8e45160659c4f6e751d6271 (Windows), ef51648e6acc71360378721849d9f12a4eeff2ac (Linux), tree 3e5d38702c799e5e07ae06879b1a37485fa88a7c; seven identical case source digests. An independent SQLite connection holds BEGIN IMMEDIATE on the isolated main database for about three seconds. A second writer gets SQLITE_BUSY both before and after handler discovery, proving discovery returned before rollback and not after the competing lock was released. The same registered handler is visible throughout; after release another writer can acquire the lock, and a new Durable business call executes and leaves one completed audit. The Durable before/after calls do not prove any business route ran under the lock. No paged scanner, log import, overlapping drivers, queued drain or business latency guarantee was tested.

- Linux: `3c9cb732ce30d277400364ebeeb2cde29e84db39d9facc74be94a1ff15ab0ac1` / `9cb761c9f48eac5c65c69476577e03b8663360a4dfefc962014922cbaeff6e90`
- Windows: `a56d3040ee2b67cbb7d7f4d7dc330b75fcb4b890d2bff70ee3d8b048b2114f8e` / `084392ad16bb975d9a6ed7eda75fd92334b8cbc7938a3dcfc690bd6aca22460d`

## Batch 112: Unrelated SDK queries during active cursor scanning (E08.01, E08.03)

Native Linux x64 and Windows x64 PASS. Windows test 151ee4d4dafdc4e68697fed4d36965b2aa4faeab, Linux patch application c7264c4906e5bbd6d9c4f2fdfe51311ddbf187fa, shared tree 8037b31fef400411b2a6de00487743f78f69d4a7 and seven identical source digests. An isolated SDK storage domain scanned 12,288 independently enumerated rows in 32 cursor pages; no skipped or duplicated IDs. An unrelated domain completed all eight correctly scoped queries before the last page started. Each query's monotonic call interval overlapped an actual intermediate page call, rather than only a pause between pages. The oracle proves the unrelated query can complete while the cursor workload is still running, not that internal SQL statements executed simultaneously. No main-write lock, log import, same-source serialization, or latency guarantee is claimed.

- Linux: `346e9a2a4e56d72723c8865af1cb02a27516b10ba1fc89ad69723dba4019f256` / `0b7ff3717e5e3191968502ca49551cd4a89df93b026d52b09b126ac6c1ae7524`
- Windows: `3938e2a4e5a3e761005df07a7ee55f203d08593362e7b925e7417bedf384ce77` / `a628db0bd28173c1e889640d6651b4c3e878bb7ff06c663b80964c94d808baab`

## Batch 113: Exact audit lookup and restart at 100,000 rows (D12.01, D12.02)

Native Linux x64 and Windows x64 PASS on the frozen candidate. Windows test 386da63f8b2e3b53a5f36d239c8e52c8f5dc05dd, Linux patch application 6d065c58e7c1d04d94e9eefed9e81cec563f9a08, shared tree b47b782c39cf39b7e150073efb2f9a39dfd6b65d, eight identical case source digests. The 100,000-row audit baseline contains 99,999 synthetic historical records and one real completed SDK-domain request under that history load. Independent read-only SQLite checks agree before and after native forced exit plus restart (SIGKILL on Linux, TerminateProcess on Windows): first/mid/last fixture messages and the real message retain exact IDs, status and raw stored payload, while logical ID lookups recover exact child sets. The whole seeded history matches the independently generated digest `496150bb8dc6d6c6dacf42730a95cc0335a09c6d57fc5fa3b9ab5d6cff29eff5` on both hosts. A new business call executes once after restart, adds exactly one audit row, and does not alter the audited original result. This is about retained history, not 100,000 actual executions, a public query endpoint, a commit-boundary crash, startup memory or the million-row tier.

- Linux: `6884d3d503989292b1bda056063727c99a04784df87b1a37234498618500da74` / `deb8fc5b994258cb11a6174161c9f38a73df3534637b837371a9105a0d67903b`
- Windows: `4c7dcd074b82cc287f4eea65d0942d4663656d02f2b42f8a0883e2c97c2e2ad3` / `b294b583d0bdc27c88e9e4b95a7154165235dad7d0e28a78bb87f3923b844761`

## Batch 114: Million-row Linux audit with same-source Windows minimum-tier check (D12.01, D12.02)

Native Linux x64 PASS at 1,000,000 audit rows and Windows x64 PASS at 100,000, the required Windows minimum. Windows test a66d879f5e103f610b3507c3fb29333ba519560a, Linux patch application c957863c87f6804757afbc4a75ecfda83cef3b0b, shared tree ba88dc5961fc696736f118dcdf048330b41557be, eight identical case source digests. Each DB has one real completed request and the remainder is synthetic history; the case streams the entire fixture into its digest rather than retaining all rows in memory. The row count, first/mid/last and real message IDs, exact child sets for each logical ID, terminal status and stored payloads match before and after forced exit and restart. A fresh request executes once and adds exactly one audit row. Seeded-history SHA-256: Linux 65fb478fbb1b4d1c89b2c82d5c3364929195745dc6fbd5988b95d1f9178a0cda, Windows 496150bb8dc6d6c6dacf42730a95cc0335a09c6d57fc5fa3b9ab5d6cff29eff5. This is not a public audit endpoint, execution throughput, a commit-boundary crash, or validation of D12.03 startup memory; the lab runner's resource cap is not a kernel RSS threshold.

- Linux: 497391de780083a258962412cf814ddbfa0dd90c7a65e46994e4f56e6026d951 / 7614af8a9d302b60a4df32569bd0c5d59b03923f9fc4b4f3ab85ae6b83f709f5
- Windows: e53020b27f80a72120cd61b751032c92b65fe652e490482166d4784b95ca9fa0 / 0276aa4959b4e98057ace9100b7cf881362b4d531112073436809ba072841620

## Batch 115: Unrelated Volatile business route while a main writer holds SQLite (E08.02)

Native Linux x64 and Windows x64 PASS. Windows test 812a82ab7e466597a93d677f9ed16ee95f3e3496, Linux patch application ea48dc126a4fb2417b4181a8d132b7b1efb1c080, shared tree 534440922ba72a23e7a6eb2bb67d9a13e3c247b7, nine matching case-source digests. An independent SQLite connection holds BEGIN IMMEDIATE in the isolated lab. A separate writer gets SQLITE_BUSY immediately before and after the gated Volatile SDK request. The during-lock request begins and reaches its matching successful terminal receipt entirely before rollback, with one separately logged target entry and effect. Distinct baseline and after-release requests each succeed once. None of the three IDs appears in the durable business audit, live rows or outbox. The test verifies a nonpersistent business route, not large lock duration, a Durable route during lock, log import, overlap of multiple workload drivers, or a queue-drain or latency guarantee. The original two native INFRA_ERROR records are retained: the first source fixture registered no handler, so neither run reached the baseline checkpoint. Only the test fixture was corrected.

- Linux: 7e3ed1b126a44de449df54bebe84acf8b90edf8a837f24ee251ef3cede2e2300 / 300f4dafaae466c2c0f086361ff9a249d0058da925813f457035741d151cf5f8
- Windows: 6b60b0c172d3d4ecae86c322150ef7f8b45333b5a9272ea370e291c29a2feee2 / 636df8fc60852005c5287c11e59b75db292034bc9d38bdf9044015aa1dc8fc86

## Batch 116: Committed checkpoints during live log import (E08.01)

Native Linux x64 and Windows x64 PASS. Windows test 010e0a0d67494c8093f2d0d4dec0f7a586d4de95, Linux patch application 74e97ad3e6a071ad2c7f788ca492a87a097ed6c7, shared tree 1ee9360c8397061f5e94cf29150d8269e040cb9f, 7 identical case-source digests. A setup writer delays import until all 12,500 real SDK log records are verified in the spool and none appear in main history. After releasing it, an independent reader observes 62 Linux and 61 Windows strictly intermediate committed cursor positions in the accepted range. The cursor then reaches its known watermark; the accepted range leaves the spool and all 12,500 ordered history tuples match exactly on each platform. Only log_import as a single workload driver. The independent SQLite reader observes committed cursor checkpoints before the accepted range finishes draining. Does not establish overlapping workload drivers, observer service during import, fault recovery, or a latency guarantee.

- Linux: f4aa52b396e815fe15b9d410d6cc7af2d5c144b8f58e4afef142720f2a6d97be / a5c5dee4b53ff30b99cd91cb9024662ec84a74808fa4dfb9aaf7619a8aabb459
- Windows: a92e352093d15132c23773ef5991063eede45f41991db6616dc905ab48b07525 / a6b48da99140a5d97d32d6f3244404f10dc0ef410dacfe78d7bfdb2eeecd771f

## Batch 117: Real SQLite writer contention at CLI Durable admission (D10.01, D10.03, D10.04)

Native Linux x64 and Windows x64 PASS. Windows b9400ff512446f448af8780a7aee14342d76667b, Linux 9a18f988138c638c371d64c617d14f0b48f36d8a, shared tree d8bc66c87bf0ae0b8971a5bbdc8fd9bae95145be, 7 matching case-source digests. A separate writer observes SQLITE_BUSY before and after the real Durable call; its caller receives execution_failed with kernel_persistence_failed and persisted=false while the lock is still held. Independent handler trace and SQL show zero failed-request executions and no durable rows for it. The previously completed row remains unchanged across all SQL columns; releasing the writer lets a fresh request complete once on the same instance. Both first runs are retained as FAIL against the original assertion: it expected the SDK ingress error label, whereas this CLI path uses the ledger diagnostic. Only the lab assertion was corrected, not product code. CLI Durable initial persistence under real SQLite writer contention only. No independent observer stream, progress or terminal write fault, media damage, unreachable client, or different SQLite error is claimed.

- Linux: db86ab07e211c3169642ba948192a7d39fa102e4f0f618b36e3578e61e6819e4 / ce21121a7ea36b56a5a753643aa3858b208bb806fc918651e9d4eeb6093370d3
- Windows: 5b897de38deb34c5e23664738fcdd8bd3117d761ad8baf1a2dba413c164bae1f / 1cc21c5806373c22282dab7b4e680e0b2ae569b2251377849af197cfd672fe7d

## Batch 118: Public observer and ledger agree on a failed admission (D10.02)

Native Linux x64 and Windows x64 PASS. Windows 77bacf331d698fb493cc7c268d46109b04b60866, Linux 05d886baa377d0fd83658a0d38fda747f71afb9d, shared tree 0edcc3e3e10dea7b5f6c90ec708ddcfb927c90ac, 9 matching case-source digests. Under genuine writer contention the original CLI request fails. A separate Python SDK domain queries the public observer history by message ID and sees exactly one execution_failed observation with the same logical ID and details, including persisted=false. Independent SQLite reads under lock and after unlock find no matching live, outbox or audit row; only the two successful controls reach the worker and both show all four observer phases. One CLI Durable admission BUSY attempt per platform. The public observer history is queried after unlock; it is not a live observer subscription. No progress or terminal write failure is claimed.

- Linux: da3ed6706823f79b9e7a1cda7984f9c81b82b8b8ff4ade79e36ce4c470a4b73a / 1260686ffbd42c933db009cae11c18083ab9adba64250039693851d3f24e58aa
- Windows: 3b0c281b296ea87f5dd8a5600b8e87677a70504eaef19292c00e62a42bf491a5 / 1471862bc33aa4d4b3c107f4259881316e071fe6b6882002c690e879297114ac

## Batch 119: Paired source and target disconnect from one gate (C11.01)

Native Linux x64 and Windows x64 PASS. Windows a7923e97fad173d8cf4de5df0962825b022602b2, Linux 5d674f012827ded2ddde8c3da9244b43da922a56, shared tree d484bb8deb0dd3330b627a7130425cf00cc38358, 10 matching case-source digests. An ordinary call enters the source, which sends a real Durable request to the target. Both handlers independently publish their gate-armed IDs; both requests have actual Started and outbox rows before a common release. Both operating-system processes and both routes disappear. Independent SQLite checks find exactly one execution_failed/unknown terminal per original ID and no live or outbox residue; the original CLI also sees failure, and unrelated requests before and after succeed on the same kernel. Both processes independently self-exit after observing the same release gate while both requests are already Started. The sample does not assert simultaneous OS exit timestamps, both possible exit orders, self-issued supervisor operations, or reciprocal lifecycle calls.

- Linux: 326356f0d094aeda2a430a1872761eec81bbcbf36700394b0cac40c2fe24a7b7 / 0b4d97478dc4300ccb3822beef543bd44f3bcbf89e96634346eefcf55a7c4695
- Windows: fd536d9d907fb8bf6ec0266de482011d43c98ca237bc3650effa9672f875b4af / 736069d4d9a170b1be7c7c6e69368e3a28cb737f263709f1aaf24ce93f39464e

## Batch 120: Public SDK self-stop and self-restart (C11.02)

Native Linux x64 and Windows x64 PASS. Windows 4ed1a10a26c87b5930e779e6e67e8ee46deae4f3, Linux 632f8fbdb152c7ee7e43747ef63c9b434b4cd1af, shared tree 40cfa715b2f6408ad38b7fb40e66a6b06ca81fc1, 9 matching case-source digests. A disposable domain invokes the real supervisor operation on itself. The original process exits; the stopped route is absent and rejects a call, while the restarted route answers from the new PID reported by the completed observation. The independent observer identifies the original source and operation, and unrelated work succeeds after each action. Only normal public SDK StopDomain and RestartDomain on the caller itself. Independent observation confirms command completion; the interrupted outer business request fails, not a management receipt delivered to the old process. No self-detach or reciprocal commands, and no latency SLA.

- Linux: bfd167a176edaa3fdb4a41ee3ee1373ce876b2fc3fc1b5ca9203908752bb1a4b / 9c2b3bda11415155d93a7399151dbcac608b1ba46ebb6863fbddcbd2b22b049f
- Windows: fb963bfa9079f77fe00caa781398514fd3c811decdc9ee6b079587fba1c2e6ee / f8ca59ca162ed0f89dd5e5968268ff6cc3a4e584024f47bbb8b6e173b464c004

## Batch 121: One-way SDK management of a separate peer (C11.03)

Native Linux x64 and Windows x64 PASS. Windows 8d584d92df4c49ffe688b79b95149e366b8bbe17, Linux 263be65b139ad2a078255324baf6cbad0fd31b35, shared tree ac0fcd93de7551fc8a4c99287fa847ac346b0fe7, 9 matching case-source digests. A surviving SDK controller restarts and then stops a separate disposable domain. Each real management receipt matches exactly one completed public observation by original ID, source, operation and details. The first action replaces the old OS PID and restores the route; the second removes the replacement PID and the route. The controller survives both and an unrelated worker still answers. Only one direction, one authorized test controller, and sequential restart then stop of the same peer. No reciprocal or concurrent lifecycle commands, self-management, or latency SLA.

- Linux: 47b73fee1f7f2ccd527dca36f8b3df4b549756f78ac7aa0cca02e90cdf132c49 / 88a505e49ae085f8cfa644425178f95d4e3c25e88d31139223081854c6bb7737
- Windows: 9231ce006db2ffd77ca90cd3528466fb985241e75ca3f62bf7f1b11b648ec1f4 / a47dba11475773aa170aaf4c01c1c060fcc9d233c28fb03f7aa47c9ee5afdef6

## Batch 122: Bounded 10,000-message mixed policy workload (E10.01 / E10.03 / E10.04)

Native Linux x64 and Windows x64 PASS. Windows a1b0f84604b2bbb521080c3b8eb3a0fe3603d301, Linux 1ab5449b60ff0358e57db245aac24d54274deaaf, shared tree f998f9c221f8330e165fb488dbaebed036c779c6, five matching case-source digests. Each platform exercised 10,000 real SDK requests: 3,334 Durable, 3,333 Volatile, and 3,333 Ephemeral, deterministically selected by index modulo three, with at most eight outstanding. Sender acceptance IDs, independent worker records, and exact terminal data match for every request, without duplicates. SQLite verifies exactly the 3,334 expected business audit rows by ID, policy, status and payload; neither other policy has audit entries. Both platforms then completed 30 fresh requests (10 per policy) on the same instance, with 3,344 total Durable business records. Case-specific counts and concurrency come from the reconciled results, not the generic runner defaults in the manifest. One 10,000-message seed at eight in flight, followed by one verified 30-message reload. SQL live/outbox rows are zero at each drain; no process, handle, observer or temporary-frame baseline, history bytes, repeated reload, higher volume, SLA or soak is inferred.

- Linux: 9451bfccdbd4bae5bf6a8e3fd67e2683d57110dcf1864efc44bb1f5c1c6fc768 / 589110c4997a08c3d3c96db2ff6d038bbd8cb1db4c53ddcca433b490dac94bea
- Windows: bdfcd23ba9379dbcdce33b30f293491139750c4bba628f9f51f9da0a95bd9f76 / b1c9fde5809e9e1b36c69671a1c97137d789e71388066e6a81aa2b59c25a3ff4

## Batch 123: Node-to-Python SDK delivery across a gated rolling update (M02.01 / M02.02 / M02.03)

Native Linux x64 and Windows x64 PASS. Windows 59be5758d1a958dd3fd709e5f3170f9fd3b0a924, Linux f3712ea92c52da5def2382f653eb2f5443ca4f11, shared tree 0320366fc2daa4f5d41f58818bd99ca46b7a7d1b, 11 matching case-source digests. A real Node SDK source submits a Durable call which enters the old Python worker and remains Started with an outbox row. Another Node source completes a call under the old schema while the candidate is not ready. After the public catalog shows the new instance and schema, a new call through that source completes under the new schema while the original ID is still Started and unaudited. Only then does the test release the old worker: the original Node SDK waiter returns the old-schema result. Independent execution logs and SQLite audits match all three IDs, with exactly one effect and terminal record each. One successful, gated cutover for Node-to-Python only. This does not cover candidate failure, the reverse SDK pair, Rust, a delayed raw frame, or a timing guarantee.

- Linux: 81e1f59cd0ea6d5bacbe7cae4efc548fd37707e4f06d32f5e1a5d7ea24d507e8 / 382b8ffd9a1a3dcdcdde0ebc6d487c81d61fe6f5fd7cad3301b5b9c314b4c48c
- Windows: 58ed0d85d17e1ccff0c39dd8b1d8cbd728a5a6fecbb998bd4ac239e0592b8456 / 2f50b404955bb531a042aeb91cb092b918470bcf8c7983b3b40b91b1e90bccb4

### B449: Original B123 authority-route evidence recheck (M02.02)

B449 retrospective: original native B123 records independently verify public full catalog worker.work active instance 4/4 (legacy input and old_result output) before and while the candidate waits, then active instance 6 (current input and new_result output) before the new Node call; the update receipt names instance 6 with a changed PID. The held old call returns its original terminal only after the distinct new call completes. Three exact message IDs and ordered old/new worker entries/effects, three catalog replies, three outer Node replies and three inner terminals reconcile to the nine original durable audit rows. Integrity and zero live/outbox confirmed from a private forensic copy; original DB/WAL/SHM and original manifest/results byte hashes unchanged. Windows 33 and Debian 48 CLI rows, eleven source digests, frozen executable/wheel and Node SDK digest matched. M02.02 old_bound/new_active authority_route only; no new execution, continuously sampled transition, other pair, failure mode, timing guarantee, or whole-family qualification. Original tests: Windows `59be5758d1a958dd3fd709e5f3170f9fd3b0a924`, Debian `f3712ea92c52da5def2382f653eb2f5443ca4f11`, shared tree `0320366fc2daa4f5d41f58818bd99ca46b7a7d1b`. The two original B123 run fingerprints above remain the single witness pair per platform.

## Batch 124: Cross-SDK requests survive a candidate rejection (M02.01 / M02.02 / M02.03)

Native Linux x64 and Windows x64 PASS. Windows 96ca5bd99b8b1b42e8cb5b207a0cb06672c23db1, Linux 12f7e9f014e682323bf132f1265e0549b6c40cb5, shared tree a18a0f58db0104fbd99276e02ed5e0c1d8ff28e3, 13 matching case-source digests. A Node SDK caller's original Durable request is Started before the Python candidate enters on_start. Releasing the candidate's gate causes the intended exception, the real update command reports update_failed, and the candidate process exits. Independent catalog queries before and after rejection show only the old active instance. A CLI call with candidate-only input returns contract_invalid; the candidate records no business entry. A second Node SDK call then succeeds on the unchanged old route while the original ID is still Started, has one outbox row, and has no audit row. Releasing the original request returns the old-schema result to the original Node waiter. Independent handler traces and SQLite audit prove both business calls completed once each. Only the Node-to-Python pair and an explicit Python on_start exception before Ready. No other startup failure class, unrelated SDK pairing, transient route sampling between checks, or timing SLA. A retained Windows attempt passed its functional assertions but was excluded because the new fixture had CRLF bytes; the same-tree LF rerun matches the Linux source fingerprints.

- Linux: 906ea9c9428dee4b4731a7705735cb96c9d868685cbe2aff4827bc873635be50 / 536a93d1be6e1fd3f62e508ca807f576d780d5a9dd1da8c56c37ee7ab2a2eedd
- Windows: 0ddc5d7a5ac233fe15394924edbdb698877a05eb305cc915d25e0ab784afeddf / 132c94a48de9910b11c07a081727749941bd5513b705257338265dd90fb8088d

## Batch 125: Python-to-Node SDK delivery across a gated rolling update (M02.01)

Native Linux x64 and Windows x64 PASS. Windows 851d0450b424290f6888ce6a740efbe35d8c28f8, Linux 55812857f5b0c39849a4c0114020c3580c1ae25f, shared tree 3a948aad4b1c6d3070a9a169bc8b52457d63d58d, 11 matching case-source digests. A real Python SDK caller's original request is Started at the old Node worker. Another call completes under the old contract while the candidate is held before Ready. After public discovery shows the new instance and schema, a fresh Python-to-Node call succeeds while the original request is still Started with an outbox entry and no audit. Only then is the original worker released; the original Python SDK receives the old-schema response. Independent handler logs and SQLite audit match all three requests exactly once. One successful, gated cutover for Python-to-Node only; no candidate failure, Rust, or timed SLA.

- Linux: a863b99ee495023d99655951857f21a3d245fa81cfa358a5138145676d4a195a / 1b8b23fcec8a2100784f3ef8e1b6f87b7a039b6511afd76ab082bd70c0f5b835
- Windows: 95a62b6395cfb23dedcb4b2bd4883dfe74ba8ca0b8716226e1bc458aace7c62a / 7f4a4259cee88d40423103431e16b9e34bbca83c177f3f564a4778e47715c6d4

## Batch 126: Reconcile C4 state after same-name races (G09.04)

Native Linux x64 and Windows x64 PASS. Windows 336406c9c4726dba39cfc33375288d0c35563fdc, Linux 07c5d3a36bfc1ead1f9e769e744eef94a60af4cd, shared tree 124e2acfef0f5610032c53f975028d586474f26c, 7 matching case-source digests. Each platform ran twelve isolated same-name trials with measured overlapping SDK intervals: three each for put/get, put/delete, get/delete and put/get/delete. The put is the public Python VFS close/adoption; get records metadata, not an overlapping read of bytes. After each trial a separate SDK caller lists the namespace. An independent SQLite query and direct comparison of committed files verify the same paths and sizes, unique index IDs, whole fixture bytes, no unindexed committed files, and unchanged control objects. The staging directory is counted separately and had zero remaining entries after each trial on both platforms. Only reconciled post-race state is credited (G09.04 after_race). Client intervals overlap; no claim is made about internal linearization, guaranteed race winner, payload reads during overlap, or unknown put results. The G09.03 ordering guarantee remains SPEC_GAP.

- Linux: 643a8411b0257054e7dd6eac792b2b47e45bd9725a0341b38c3b006fd48193f3 / 06c23363a7061ceb9c30b5be1eb41c56686036ba1e9b87301b5f7763e2fe0927
- Windows: c8b1aa7d373f0a1c7646861a93bfe7dba19cfda8a97228c470436429ceabc9c7 / 7d0e08509a13a8718139884e3c7392814394a958a4d9a38e4b311805289656d4

## Batch 127: Python callers retain the old Node route after startup rejection (M02.01)

Native Linux x64 and Windows x64 PASS. Windows fa8b8ba827bae4db25bea19474fbfaf995f8158a, Linux f7e84a419c4900c0d6a64eabb65ab1684c53d9f6, shared tree ffd782711bb4fd438955eb1f5fb50f57f0b39113, 13 matching case-source digests. The Python SDK's first request remains Started in the old Node worker. A distinct Node candidate enters onStart, receives the release gate, reports its intended startup error and exits; the update reports update_failed. Public discovery still reports the old active instance, and candidate-only data is rejected. A second Python SDK request runs successfully on the old instance before the held request is released. The held Python SDK then receives its original old-schema response. Independent fixture logs and the SQLite ledger verify exactly one effect and one terminal audit per successful ID, and no candidate business execution. Only Python-to-Node with a pre-Ready onStart error; no other candidate failure modes, Rust or timing guarantee.

- Linux: 4aa4a533722ac1bd322a4f5caedae908da129ff53acd7dfcd9c1d544cda2d5b1 / 686500ae60735095f79f5bf7d92cb0a7e0b7dd2e38f3061cef6554ab72633517
- Windows: 771d3b73b4b35e5735f51ae45dc1c203613b134f135c00b3c1c8299b306a75b8 / f23643b141160470eb89811f5c51ef26fd2a9a809d5f203636dce4d9a0ac0880

## Batch 128: documented Windows host shutdown while a handler is active (J11.01)

Native Windows x64 PASS on fixed candidate ab9780cb. Test 795c38de83ba5d93f5db2f094b2058ff469e3c1a, tree a8ab70f7facd7ea6e5e096da66768e4f82d30b43; all seven case-source fingerprints match the Git blobs. Before signaling the documented host event, the original worker handle was live and a real Durable request was Started, with outbox and no audit, behind a closed fixture gate. After the event, the host returned exit 0 without a forced kill; the original worker handle was signaled when checked after observing host exit. The caller did not report success, the handler entered once and never reached its effect, and the isolated ledger held one execution_failed/unknown audit with no live or outbox row. Only J11.01 normal/windows_x64 is indexed; no Linux result, new lifecycle admission during drain, retained-reference handling, or guaranteed ordering between the actual kernel and worker exit instants. The fixed Linux CLI control-host path has no corresponding orderly stop signal; forced exit is not a substitute.

## Batch 129: owner retrieves completed results after deliberately not consuming them (E06.02)

Native Linux x64 and Windows x64 PASS on fixed candidate ab9780cb. Test fc140874fd38fc89fbb75fb399e094ba57f0fb8b (Windows), fde769ba4fa2ff0a00b73ce225d5d7d9d2a3c2d2 (Linux), common tree 6b4ca2f7a7ccde54b4022ecdc9f3254018ddd610; nine source fingerprints agree and match the Git blobs. Each host delivered three successful and three business-failure terminal receipts to Python without starting a result waiter. Independently, all six audits were already terminal and the outbox and live rows were clear. A separate CLI request completed before the controller opened the reading gate. The original owner read all six receipts in reverse by their original IDs, without repeating target execution, and its six result slots returned to baseline. The retention checkpoint had one terminal receipt per ID. Only E06.02 known_not_forgotten/pre_disconnect is indexed; this is deliberate application-level non-consumption with the transport still reading, not disconnected retrieval, wire backpressure, SDK close, saturation, or another SDK.

## Batch 130: seeded call/storage/lifecycle schedules (M06.01/.03)

Native Linux x64 and Windows x64 PASS on fixed candidate ab9780cb. Test 13135a59719b0ddd33cbdd8b3b547271711c594e (Windows), 80b9e68977298a9bbc4b15a871d78ee4cec76060 (Linux), shared tree 329d4757d241e63ba5cbfdc0f86f3b1e95835d1e; seven case-source fingerprints match the Git blobs. Source: public CLI. Target: Python probe, one isolated worker per seed. Both platforms replayed the same ten-step sequences: 317: roll, write, call, write, write, call, roll, read, call, read; 104729: write, call, read, roll, call, roll, call, write, read, write. The independent reference model agreed with 12 unique Echo executions and their audits, six persisted records with exact contents, six reclaimed owned PIDs, no stale route, and empty live/outbox at the final checkpoint. The initial oracle compared an empty duplicate-row list to numeric zero; those false-negative attempts remain private and are excluded, and the corrected identical tree passed on both platforms. No single fault was injected; no subscription, object, concurrency, or leak-trend claim.

## Batch 131: one selected startup fault in a seeded sequence (M06.02)

Native Linux x64 and Windows x64 PASS on fixed candidate ab9780cb. Test baae16535827b54ba1a51dd25d477b1ba0732643 (Windows), 887f6c6740f55debf3c1690769bbb5544efb6dc1 (Linux), shared tree 0f778c625c2f45e18783e591d210a98849092b1c; eight case-source fingerprints agree and match their Git blobs. Seed 52183 generated write, call, call, write, candidate_start_error, read, call, read, write. The one candidate entered its synthetic startup fault, the public update returned update_failed, and the candidate PID exited. The original PID and routing instance remained in use before and after, and all six real Echo executions matched their terminal audits once, with three expected records and no live/outbox residual. Only this nominated startup cutpoint was tested. No failure inside an already-admitted handler, fault combination, or whole-family acceptance.

## Batch 132: seeded Python virtual-file schedules (M06.01)

Both native Linux x64 and Windows x64 PASS on fixed candidate ab9780cb. Test 8fab66395a89394c0c97c1bacde596374e92eb2f (Windows), 5e36cf5b750dde618b9ad23fa0933092ae5fa7bf (Linux), shared tree ba60e64d362b0745217e96c218fa72e59c555336; seven source digests match the tested Git blobs on each platform. Seeds 19 and 8059 produce two 14-step, serial sequences of public Python object put (VFS close), read/absence, list and delete. After every step an independent model, read-only SQLite index and actual committed files agree exactly, with unique objects, no stray committed or staged files and one unchanged control object. Both platforms finished with only that control object. Only M06.01 object/predeclared_repeatable is indexed; no concurrent operations, injected fault, subscription or full family result.

## Batch 133: seeded Python subscription schedules (M06.01)

Both native Linux x64 and Windows x64 PASS on fixed candidate ab9780cb. Tests 74eb158cf88398e1101470023805602b60d7f212 (Windows), 2d1f8ac834390bdfe96948dfd5c3fb4f896c12d5 (Linux), shared tree 44bf205f8b9930d98f57f5de13a9fbdef23e9fec; seven source digests match the tested Git blobs on each platform. Seeds 209 and 3001 toggle telemetry/notify and logs/notify respectively; each has four publication checkpoints covering fully subscribed, both disabled, one restored, and both restored. The unchanged peer logged 64 callbacks, and the toggled client logged the exact 56 expected callbacks without any disabled-stream delivery. Independent handler logs and SQLite terminal audits agree on 32 uniquely executed business requests. Only the subscription/predeclared_repeatable variant is indexed; the observer stream was a control, not toggled. No concurrent subscription changes, disconnect, other SDK or whole-family acceptance.

## Batch 134: ordered source and target detach followed by kernel recovery (M05.01/.03)

Both native Linux x64 and Windows x64 PASS on fixed candidate ab9780cb. Tests 0f4bfbef194c2fff28b7b03d349870bea49c1e2f (Windows), 7be466991c12f053ec2d08445fdc4fec5ee8f3ba (Linux), shared tree 7dc9c5f2c742ab3c6722f11741a5e4c542cdd2c3; ten source digests match the tested Git blobs. Monotonic process-exit observations verify source detached before target, then isolated kernel exit (SIGKILL on Linux, TerminateProcess on Windows), then new-kernel readiness. The original target request remained Started with the same outbox row after the source exited. Target detach settled it as outcome unknown. A different peer request was still Started at kernel exit and recovered as outcome unknown on restart. Independent handler logs record two old entries total and zero old effects; same-name fresh domains each executed one new effect. Both old audits remain singular and unchanged, and live/outbox are empty. Credits only the nominated order with Durable and the bounded post-restart model/effect/ledger/outbox. No reversal, repeated restart, or mixed-policy conclusion.

## Batch 135: target detaches before source, then kernel recovery (M05.01)

Both native Linux x64 and Windows x64 PASS on fixed candidate ab9780cb. Tests 77609c42464181ed14baf7deb8272f76ed629ff7 (Windows), 4eeb890d1632050bfadedd5509ad12e851514e3d (Linux), shared tree 819d03dbc811e9575f9666d7dba6c3d3d8904219; eleven source digests match the tested Git blobs. The controller observed the original target process and route gone, with its original Durable audit already execution_failed/outcome unknown, while the source process was still alive. The source then detached; the still-Started peer Durable request recovered as outcome unknown after the later forced kernel exit and restart. There were two original handler entries and no original effects, each new control ran exactly once, old audits did not change, and the final live and outbox tables were empty. Indexes only the reverse order; no second restart or mixed-policy claim.

## Batch 136: two dirty kernel restarts on the same ledger (M05.01)

Both native Linux x64 and Windows x64 PASS on fixed candidate ab9780cb. Tests 235432ab1e5629e019420891ec11d862facf6f65 (Windows), 868ad41fd7b045731f83c78c12e26b8b5d1ce413 (Linux), shared tree 9e7eda11c642283917749c9a578c4a41e72b74b7; seventeen source digests match the tested Git blobs. After a source and target detach and a first forced restart with an outstanding Durable request, a new handler on the recovered kernel executes the first part of a synthetic effect and remains Started with an outbox row. The second real forced exit creates a third distinct kernel process on the same DB. Three interrupted requests are terminal outcome unknown across the sequence. Four earlier audit rows and prior handler/effect files are byte-for-byte unchanged; the second interrupted request's one partial effect does not repeat. Reattaching the original target name permits a new unique effect, and live/outbox finish empty. This credits only mixed_with_second_restart (Durable); it does not claim mixed policies, other restart schedules, or family acceptance.

## Batch 137: mixed policy intake across three target domains (M05.02)

Both native Linux x64 and Windows x64 PASS on fixed candidate ab9780cb. Tests cc33c38215fc607bc474494c98a5f8659647bb53 (Windows), abf5544b47d562c8ad656e81bf25e8a0dc78dcc4 (Linux), shared tree 13b9bb1544455c12c5667539389e94b8cad85470; eight source digests match the tested Git blobs. One SDK sender submits all three policies to each of three domains. All nine distinct IDs reach Started and are held simultaneously before the gate opens. The lab fixture reads the actual Kernel-resolved delivery field from the incoming message without modifying the frame; only the three Durable IDs have live/outbox rows while held and terminal audits after draining. Each ID receives four stages and produces exactly one externally recorded effect. All nine return successful results and queues drain. The first Linux run exposed a fixture oracle that incorrectly required concurrent effect completion to match handler entry order; private raw results were retained, then equality by identity and count passed on both platforms without a product change. No ordering, interruption, saturation, or family conclusion.

## Batch 138: committed log import advances during real page calls (E08.01)

Both native Linux x64 and Windows x64 PASS on fixed candidate ab9780cb. Tests 724f1a12d7dce1030c0b750c186559a9104ebfca (Windows), 28a05d39f1108509d98fed1893386e2c7c0af79a (Linux), shared tree 0ff47df31f1bda563d8856a8fcef9a55024fe04b; ten source fingerprints match the tested Git blobs. Each run observed 12,500 ordered records accepted into the isolated log spool, and verified their complete import and removal from the spool. Separately a real storage scan read 12,288 exact IDs across 32 cursor pages. A monotonic clock and independent read-only SQLite cursor samples bounded 56 distinct intermediate committed cursor advances inside 10 real Linux page-call intervals and 41 inside one Windows page-call interval. The qualifying page intervals start after writer release and both cursor readings are below the accepted terminal watermark. The same run credits the two driver labels for one pairing; these are client-page intervals and committed DB progress, not proof of parallel internal SQL, fault recovery or latency bounds.

## Batch 139: ordinary owner storage operations against an independent record model (F01)

Both native Linux x64 and Windows x64 PASS on fixed candidate ab9780cb. Tests dbe2fc9290a51b4737d3290d1aa495e74c9bc00a (Windows), f6d5361ee95a1af70cdc79d7e621eca39fa5045a (Linux), shared tree 6cdf980ac14571dacedd9007c439018384a9c742; six source digests match the tested Git blobs. Ten mutation checkpoints and 40 distinct public SDK request IDs per platform verify insert/read, empty lookup, duplicate rejection preserving all SQL fields including both timestamps, upsert that keeps the original creation timestamp and records the new message ID, both patch and replacement with existing/disjoint keys, one existing deletion and a missing-delete no-op. Public lookups and independent SQLite records match the separate expected map after every mutation; the unchanged control row remains exact. No explicit JSON-null/missing payload assertion, concurrency, cross-domain access or whole-family qualification. On the first Linux launch the wrapper named the not-yet-created documentation parent; it stopped before running, and a fresh launch used the correct parent without a test-source or product change.

## Batch 140: explicit null, omitted Python argument, and object control (F01.05)

Both native Linux x64 and Windows x64 PASS on fixed candidate ab9780cb. Tests 7b30dfa3300a3d145bab303f4fda50ac06403bd3 (Windows), 412d34f9407c70fc71bbe9a53c28080454378b1c (Linux), shared tree ca40f2b22c9772ae39f8401e6344d2bf228e27fd; five source digests match the tested Git blobs. Three public SDK inserts and four independent lookups had seven distinct request IDs per platform. The persisted JSON text and SDK readbacks agree: explicit null is a present record containing null, an object preserves its nested null, and omitting the Python SDK argument entirely stores and reads an empty object. A separate nonexistent ID returns zero records. Witness indexing credits explicit null and object control: SDK-level omission is not an omitted raw transport field. No other SDK or whole-family conclusion.

## Batch 141: durable result retained without its original source (D07.02)

Both native Linux x64 and Windows x64 PASS on fixed candidate ab9780cb. Tests 309fd9089ad53c03320e17850c4836d9fb428dc3 (Windows), d178a2cf8eaf8d6637ebd75e23b3c48ecc896222 (Linux), shared tree a391dc2552059056a6650d9623393769dda94520; nine source digests match the tested Git blobs. After the original source detached with the gated target already Started, the target executed exactly one effect and its committed success matched the independent expected result payload. Lookup by original message ID returned the same audit after attaching a fresh source and again after forcing the isolated Kernel to exit and starting a different process on the same database. A fresh same-name source and target then completed a distinct request exactly once. The original full audit and handler effect records were unchanged; live/outbox finished empty. Only the source-disconnected terminal result variant is credited, not wire receipt cutpoints, stale-frame capture, or family qualification.

## Batch 142: literal field names and match origin in storage filters (F04.02–.04)

Both native Linux x64 and Windows x64 PASS on fixed candidate ab9780cb. Tests d67d2f6dd7c8014a6366d68b9bc6db212cb3924f (Windows), 2401515626df91e91d70148081fab03bdd2a600e (Linux), shared tree 96093a2cf2b66ca1dea598add529a64ebded81ff; 7 source digests match the tested Git blobs. Ten fixture rows and 18 public queries per platform verify Unicode, dot and bracket literal keys with ASCII and Unicode values. The nested-only object and array rows do not match the equivalent-looking literal keys. The independent model checks data-only, params-only, both, and neither; one two-key positive spans columns. Filtered IDs, values, order and counts match with limit 1 and a limit larger than the matching subset. The first Windows run failed while the lab decoded its UTF-8 trace as GBK. A separate Windows run with Python UTF-8 mode passed without changing the candidate, wheel or test sources; the failed run is retained privately.

## Batch 143: typed JSON equality and negative controls (F04.01)

Both native Linux x64 and Windows x64 PASS on fixed candidate ab9780cb. Tests 530ce9ace2ac66717d74887bcea36f0f7f6d9b82 (Windows), da0034d9cef9a4b3e708fc3cf34f6341a4dc2db6 (Linux), shared tree fb25e1ddf05fe485db79170004f2b6cbf56694d3; 7 source digests match the tested Git blobs. Eleven independent seed rows and thirteen exact public lookups per platform verify that a missing key does not match explicit null, booleans do not match numeric 0 or 1, a numeric string is distinct, and an unequal float returns nothing. Object-key reorder preserves equality, changing a nested value does not, and array order matters. Returned values and IDs match the reference set and independent SQLite storage. Only the tested equality/inequality inputs are credited; this does not compare an equal-valued integer and float or assert a raw missing-key predicate.

## Batch 144: fixed filters across four physical index states (F04.05)

Native Linux x64 and Windows x64 PASS on fixed candidate ab9780cb. Tests 429b62bf2b64b1e24a7e9a9be1fba9105691f4d6 (Windows), 82f7d267ca6b62c916bfdfbcaacff612d6a2aa34 (Linux), shared tree c94f154c3af77e267d160bf181d9b0afb96607d9; eight source digests match Git blobs. The same five full SQLite rows remain unchanged throughout. Six public checks per phase verify exact ordered IDs, values and returned counts at limits 1 and 10. SQLite confirms zero indexes before offline rebuilding, both indexes after rebuild, only the params index after removal of the data index, and none after removing both. Data-only, params-only, both, nonmatch and missing rows are retained throughout. This verifies observable equality for those physical states, not which query plan ran or full-family acceptance.

## Batch 145: committed history survives a different terminal COMMIT failure (E04.03)

Both native Linux x64 and Windows x64 PASS on fixed candidate ab9780cb. Tests ce75fafd8e7c6d97261fb26bde2bfc6bf5b3bc65 (Windows), 2527d3499b6e83adaec354e1ddf0636120def20a (Linux), shared tree d23ea7945e1a57a5eb427253fd822e1aa235c5a6; ten source digests match Git blobs. The shared deferred-constraint probe independently calibrates a COMMIT-only SQLite failure, observes the real candidate reject terminal persistence without a success receipt or audit, and confirms the original Started/outbox rows survive rollback. An earlier request to a different domain has an unchanged full terminal audit and unchanged business row throughout the fault; the same domain can read the old record afterward. No saturation, disk-full condition, whole-family qualification, or product repair.

## Batch 146: six frozen storage sort forms across cursor pages (F07.01–.04)

Native Linux x64 and Windows x64 PASS on fixed candidate ab9780cb. Tests 6c20c00e6d160bd6a97990577a06bd0ee8daf33e (Windows), 1529e883f0e07e203829f65a67e8f018aace41e4 (Linux), shared tree dcc37f3e141162d224f98d0d78c697c1702f4246; seven source digests match the tested Git blobs. Each platform made 116 public queries across ascending and descending creation and update timestamps, and data/params integer and binary string keys, at limits 1 and 2. The independent model excludes missing, null and wrong-type JSON values; ties order record IDs in the same direction. SQLite confirms the frozen records and distinct creation/update order, unchanged across the queries. Exact page IDs, counts, cursor presence and progression match first, intermediate, last and empty cases, with no duplicate or missing eligible records. No concurrent mutations, query-plan claims, other SDKs or full-family qualification.

## Batch 147: real cursors across process replacement and valid limit changes (F09.03, F10.02)

Native Linux x64 and Windows x64 PASS on fixed candidate ab9780cb. Tests 1e8ab8a923e10f11a6d9829f69cfd01d2c0167d0 (Windows), 9a9290d92beb970fb6695154557b667859beb309 (Linux), shared tree 1c721ee8481fcc2dc28fee675f0e88b313bf9a43; eight source digests match Git blobs. Twenty-four public SDK queries per platform cover ascending and descending continuations with 1-to-3 and 3-to-1 limits. Before restart, the original cursor produces the reference keyset prefix and differs in count from a same-limit control. After verified exit of the isolated process (Linux SIGKILL, Windows TerminateProcess) and start of a different process on the same database, each original cursor resumes to exactly that prefix. Traversal reaches every expected ID once, with exact values and page termination, and seven full SQLite rows are unchanged. No cursor tampering, changed query scope, copied database, or concurrent-change assertions.

## Batch 148: exact 12 MiB nonpaged storage result (E03.01)

Both native Linux x64 and Windows x64 PASS on fixed candidate ab9780cb. Tests f13c6f76241d83d1ccd53fcb4d9369553caa4060 (Windows), 1cdc0eda763e492d69c404bcf327db675f47f0ae (Linux), shared tree 60e91b66ca2e66e7d69d8044e26a25a33eec8c5f; five source digests match Git blobs. The ordinary public Python SDK query returns 24 ordered rows with pagination disabled. The small reply is 6,860 bytes on both platforms. A separate expected result models the full contents from fixed per-record strings and compares them with independent SQLite reads, then computes an exact compact canonical JSON length and SHA-256. The measured result is exactly 12,582,912 bytes on each platform and matches its respective digest. The large result is not returned through the CLI wrapper; the lab preserves only its measured digest, length and row identities. This is decoded response data, not wire frame length, concurrent backpressure, an input-write result, or full-family qualification.

## Retrospective index: batches 48–49 (F08.01–.04)

The original native Linux x64 and Windows x64 manifests, matching artifact hashes and full per-call receipt traces were rechecked for ab9780cb. No rerun or new batch result. Batch 48: f4fbbc914ceed2ba1b8637cc8abe65e66a3bb79b (Windows), 1713b8e31d35acd57e834cc19389701db9f9f7ec (Linux), shared tree 79555a76ea6c32f90fa97057f147f4d78cfb65d3; seven source digests match Git. Limits 0 and 2,001 explicitly reject; exact 2,000+1 and 1+2,000 traversals cover all IDs via the returned cursor, with the 2,000-row page at 300,141 compact JSON bytes. Batch 49: 527d8b04ca9a89f69bc4c7f08c859eb111616491 (Windows), 8fd63861b8cdaf71ca0fd441c388945eac504c50 (Linux), shared tree 848ef7936f9a85b31d9d09130f21a1223c1f0b25; six source digests match Git. Three 1,048,000-byte bodies cannot fit on one 2 MiB page; the first page is 2,096,431 compact JSON bytes including cursor and returns two exact bodies, with the third returned intact on continuation. A separate oversized row returns resource_exhausted, and the small control still returns its row. No full-family verdict or wire-byte claim.

## Batch 149: per-operation isolation and owner record namespaces (F03.02, F03.04)

Native Linux x64 and Windows x64 PASS on fixed candidate ab9780cb. Tests de037840515db78a4a45fd3ae7a70ebd06fc9fb2 (Windows), 745dc51eb81d4a1af3a62d83eab28d49576fff9b (Linux), shared tree b017a6def57569934af339beb9f80b0db8db7358; six source digests match Git. Under one lab wrapper call, two separate public SDK writes first succeed then explicitly fail on a duplicate insert; the successful update remains. Reversing their order shows the duplicate failure does not prevent the subsequent legal update. There are four independently identified terminal receipts. The same record ID in another owner and a separate sibling row in the writing owner are unchanged in independent SQLite readbacks, and public SDK lookup agrees. No concurrent writer, mixed-state read, cross-domain transaction, or entire-family result.

## Retrospective index: batch 43 (F03.01)

Original native Linux x64 and Windows x64 records, artifact fingerprints and six Git source digests were rechecked on fixed candidate ab9780cb. Tests 7da59263be62ad69684e182a4be468504e0877c7 (Windows), 25b86de5c975f24e9d7b6f8c23ca3ed23bc153a3 (Linux), shared tree 08bb19e09c5c05ed66c4ba93874027b3b5561ada. In each of two owners, the same record retained all 16 disjoint patch fields and each of 16 reads returned one complete generation during concurrent client submission of replacements. The final records and 16 independently inserted sibling values per owner matched the full SQLite model. This is not a timed read/write overlap measurement or a rerun.

## Batch 150: complete storage readbacks across measured client overlap (F03.03)

Native Linux x64 and Windows x64 PASS on fixed candidate ab9780cb. Tests 5790d36d38141f77425b14d97a5c7cf82f4058c8 (Windows), d615ac359d039b32ee3c56b2a88ec2398662175d (Linux), shared tree c0860b4e45773646eee24eb1951a6ab8c2186e37; six source digests match Git. Before any replacement, a public SDK read returns the known baseline. Each of 48 public full replacements acknowledged its complete expected value. Each of the 24 measured reads overlaps two write requests in the same nonempty monotonic interval; each reply contains an entire known generation. The final read after all writes matches the independent SQLite record. This validates public SDK readback during outstanding write requests, not parallel SQL execution, exact internal commit order, inter-request snapshot isolation, or an entire-family verdict.

## Batch 151: Node object publication on confirmed file-handle close (G01.01–.03, G02.01)

Native Linux x64 and Windows x64 PASS on fixed candidate ab9780cb and frozen Node SDK entry (canonical SHA-256 d304b974509fe724f038a013a49d2f91dcb3acf645550e6c327fe2af8f5206b1). Tests 3a62dcfeec6d84fc9ac70d2345e5ff9facbaee95 (Windows), e9318152b2a35a9b7cdcee922ef121d13d3f776d (Linux), shared tree a667b44c149413bbbed73e07e328d0cf9cd4f000; seven source digests match Git. For 0 B, 1 KiB and 8 MiB, a normal write and sync without close leave no new indexed object and public get/list do not show it. Awaited close publishes exact expected bytes; public get/list size, virtual path and owner agree with the read-only SQLite index and full file SHA-256. A 1 KiB overwrite exposes the old contents before close and the distinct new contents afterwards, with the same indexed physical object ID; siblings stay unchanged. The first run had a lab-oracle mismatch from comparing an internal object ID to a public projection that does not expose it. The original results were retained; the final run compares the public projection and checks physical identity independently. No type, 256 MiB, concurrency, abrupt exit or other SDK result is implied.

## Retrospective index: batch 51b (G01.01, G02.01, G02.04)

Original corrected native Windows fda7036cf45d25d5791c0156f5ad532c33511751 and Linux 0976f2bc79846eb31b69f7be70a53bfadfc83c69, shared tree 2935a35340b2601bb2f8395341d262c40d259a66; five source digests and frozen binaries/wheels were rechecked. Four real wrapper receipts identify an empty file, a 257-byte file and a distinct overwrite, and an 8 MiB file. Before and after flush but before close, public listings retain the prior state; after Python context-manager close, those sizes and independently recomputed full hashes match. Batch 51b is indexed as batch 51. No new run, 1 KiB/256 MiB result, or independent physical-identity claim.

## Batch 152: Rust explicit put and discard controls (G01.01, G02.02–.04)

Native Linux x64 and Windows x64 PASS with the fixed ab9780cb Kernel and a Rust probe built offline against the frozen SDK tree dc07d5de4cafe1671b40d2c8f0573eaa63672ca9 and prior verified dependency lock. Tests b6504d8eba964bb7b3f14ff6b4ecd1fae185cfb6 (Windows), 862dfc22a24fcb7a056c11a0a5842fa599e86a93 (Linux), shared tree 5c8f3c841a9d9050a8ae6313a9843cb73d214718; seven source digests match Git. Native probe hashes: Windows 626b63b1a650af23986321cd46cd42b85cde13dc43e027499aae362ed6c0c2c7, Linux 950f9f3a37359f55d6f2b7d88c687813e4dad93bc95a35a440f83d7a3726228b. The test writes, flushes and syncs 1,024 bytes, observes no corresponding public or indexed object, then explicitly puts and reads exact bytes, also checking the SQLite row and physical file. Two controls drop the native handle without put: a staged alternate version leaves the existing file unchanged, and a staged new name creates no object. Both staging files remain separately identifiable by hash. This is ordinary close/drop and successful explicit adoption, not process exit, automatic staging cleanup, unknown outcomes, or whole-family validation. The first setup attempt did not start a case because Cargo did not yet have the retained lockfile; no dependency was downloaded or changed.

The three SDKs now have distinct G02.04 witnesses: Python context-manager close (51b), Node awaited file-handle close (151), Rust explicit put (152). The entries do not treat Rust file-handle drop as a commit.

## Batch 153: Python VFS 1 KiB and 256 MiB streamed objects (G01.01)

Native Linux x64 and Windows x64 PASS on fixed candidate ab9780cb. Tests 88b2dcd80f68dd8f62262b4287da54d639e38669 (Windows), d1a9d7a95c0d3e0bd122a82eb23374105550fe1b (Linux), shared tree 9d1c837a60c6dcd24dfc12596e530817c7486684; seven source digests match Git. Both files are written and read through the public Python SDK in test chunks no larger than 256 KiB. Each full SDK digest agrees with an independent content model and a separate streaming read of the physical file identified by a read-only SQLite query; both platforms have the same hashes. The measured full payloads are exactly 1,024 and 268,435,456 bytes. Together with 51b, the public Python SDK has evidence for all four listed G01.01 sizes. This is not a performance, memory-budget, multi-file pressure or maximum-size result.

## Batch 154: Node VFS 256 MiB streamed object (G01.01)

Native Linux x64 and Windows x64 PASS on fixed candidate ab9780cb and frozen Node entry SHA-256 after LF normalization d304b974509fe724f038a013a49d2f91dcb3acf645550e6c327fe2af8f5206b1. Tests 27de3b9e4e2296de3bf8f353d8b0553dbfb85eac (Windows) and b99e158ce19f30911cb69a73be568e6269be5f03 (Linux) share test tree 0f05aef2353b7bdff5c975fec9abdb8b704c5784; eight observed source digests match Git. Both SDK runs wrote and read exactly 268,435,456 bytes with 256 KiB buffers, and the digest matched both the deterministic model and the independently streamed file selected by the read-only SQLite index. With batch 151, the public Node SDK has real samples at all four G01.01 sizes. This does not measure process memory, throughput, saturation, concurrent VFS operations or a maximum size.

## Batch 155: Rust VFS 0 B, 8 MiB and 256 MiB streamed objects (G01.01)

Native Linux x64 and Windows x64 PASS on fixed candidate ab9780cb. Tests 1fff87d927b72fc8144bf95205010199068289f6 (Windows) and f76c7a14e67654b4c12ac037b1b7a7cad0b69d4d (Linux) share test tree ccad04ce9f7045eb76c7aa51d7145b83fffa78a5; eight source digests agree with Git. The probe was built offline with the frozen Rust SDK tree dc07d5de4cafe1671b40d2c8f0573eaa63672ca9 and prior verified dependency lock; probe SHA-256: Windows ec9c440cf7e7ffa95d628635d35d07e9220de47324667b25cc420aaf4118782f, Linux 9a8cae4ef47136543a80bc406dbc936e4f3ac522583e7c43865fa44b7d018462. Each file was explicitly put through the Rust SDK and read back byte-for-byte using 256 KiB fixture buffers with an explicit end-of-file check. The independent SQLite index and complete physical file digests match the separate fixture model. Combined with the 1 KiB Rust witness from batch 152, all four G01.01 sizes have samples for each of Rust, Python and Node. This does not measure process memory, throughput, maximum size or concurrent access, or establish a G01 family verdict.

## Batch 156: Python object MIME metadata on public get and list (G01.02)

Native Linux x64 and Windows x64 PASS on fixed candidate ab9780cb. Tests d161dad7c610ad9a9a0cb3460b132ff96d3a91be (Windows) and d9549f0252baa6b444e4ad05f91f36df44e5f746 (Linux) share test tree b4b6b371ba525d408f9451c092e69007dd524284; seven observed source digests match Git. Each owner commits objects at the same three virtual paths, with synthetic bytes distinct between owners. Both public operations agree with independent fixture expectations and read-only SQLite metadata: .txt maps to text/plain, upper-case .PNG to image/png, and the unknown .c4fixture suffix to application/octet-stream. Each listing has exactly one row per expected virtual path in its namespace, and every index entry identifies one distinct physical object with exact expected bytes. The fixture bytes are text for all three suffixes, so this verifies the documented filename-based labels, not file-format validity or content detection. Alongside batch 151's size/path/owner evidence, the G01.02 get/list fact matrix has a witness for every named variant; this is not a G01 family pass.

## Batch 157: Independent ordinary SDK requests with the same sequence (C06.01)

Native Linux x64 and Windows x64 PASS on fixed candidate ab9780cb. Tests b3763056c246bd00f0a23d6073aa9df33f38be5c (Windows) and 00018c2abce92fbdeba2cef2ffe2c1817be9145c (Linux) share test tree 0059edb74e3e2751490667957a43fea762aa9771; all 8 observed test-source digests match Git. Two different Python SDK source domains each issue their first ordinary business request to a shared target. The read-only durable audit shows sequence 2 for both requests, distinct logical and message IDs and matching terminal results. The independent receiver logs contain exactly one entry and effect per request, and neither request remains in the live or outbox tables. This does not cover simultaneous sends, same-name replacement, restart, or an entire family.

## Batch 158: Same-name source reattach and ordinary SDK sequence (C06.02)

Native Linux x64 and Windows x64 PASS on fixed candidate ab9780cb. Tests 603f50a56e56cf9c8fa16ebb8218958920e85a1f (Windows) and 5bb30b92e4428bbe6377001a9d0d1ece93c1c694 (Linux) share tree bdd3d86cc8435a9537273d199786647fba1fee3e; all 8 observed source digests agree with Git. After the first request completes, the source is detached normally, its public route disappears, and the same domain name is attached with a new instance ID. The shared target stays in the same instance. Each source generation issues its first ordinary SDK request. The ledger records sequence 2 for both, separate logical and message IDs and exactly one successful durable terminal result per request; the independent receiver logs show one entry and effect for each generation. No rolling overlap, forced exit or Kernel restart is covered.

## Batch 159: Ordinary SDK identities across live Kernel instances (C06.03)

Native Linux x64 and Windows x64 PASS on fixed candidate ab9780cb. Windows 3d54fac03c547bb578e7dd872df99ecef5bf4a85 and Linux 6640ebc1a3dfbffd7d5cd563b8c7aed49d71abf1 share test tree efd7ad5a7d5e83a9c685a002900a48b2153d8afe with all eight observed source digests matching Git. Two simultaneously live Kernels use separate databases and control endpoints and mount the same source and receiver names via the public interface. The first normal Python SDK request on each instance records sequence 2, distinct logical and message IDs, one matching durable completion, and one independent receiver entry and effect. Each local ledger contains only its own Work request and no residual live or outbox row. No concurrent sends, shared database, restart, or entire-family verdict.

## Batch 160: Effective preloaded domain boot specifications (A01.01 and A01.03)

Native Linux x64 and Windows x64 PASS on fixed candidate ab9780cb. Windows 8635ae484f8e18b8bca1bd91ecaf9d86c6b773b4 and Linux ed5ae65cb109e01371f3d4be5516f49f9186edd2 share test tree feb78b41a2adad749a603a184650204095d67eb4; all six source digests match Git. Two independent file-configured boots start one and two preloaded Python SDK domains respectively, without dynamic attachment. For each of the three launched processes a private startup marker confirms executable and working directory file identity, exact argument vector (including a space-containing argument and an empty argument), and the expected synthetic environment variable. The PID is independently checked by the host and matches the actual handler execution. All three public CLI calls reach active SDK runtime routes, each with exactly one execution and matching durable SQLite completion. The fixture-owned child processes are confirmed exited after release; this is not a Kernel shutdown test. No zero-domain, rejection, distribution, or whole-family verdict.

## Batch 161: First SDK route after empty control boot (A01.04)

Native Linux x64 and Windows x64 PASS on fixed candidate ab9780cb. Windows 86f8104875f31d329310cbf76055d6d249066a1b and Linux be6bc32917b80a768bfc929d435fc9623d9104df share tree ed90208858ebb9f87fdf35b04e1b03481607fce3; seven observed source digests match Git. Control ping returned pong and the public runtime snapshot and exact handler lookup independently showed no initial business route. The first dynamic attach returned a child PID; the live snapshot matched that PID and a routable handler instance appeared. An ordinary CLI call yielded one fixture execution and the read-only ledger showed exactly one matching completion. The subsequent detach left no active route or pending state. At the initial ping neither platform had physically created the configured C4 root. The documented contract requires remembering the root for later attach, not directory creation at ping. This batch does not test that later VFS behavior and does not credit A01.02. The earlier eager-root assertion and a later fixture error from asking the list command for snapshot fields remain in the private raw runs; neither is a product verdict.

### Batch 162: Ordinary SDK log origin independent of identical bodies

A04.02: stdout, stderr and structured_log against log_origin. Both native x64 platforms passed with frozen ab9780cb. Two independently registered Python SDK producers used identical message bodies for each of the three inputs. Six exact source attributions agreed across realtime logs, public history and read-only SQLite; per-producer completed receipts and fixture traces corroborated the emitters. Test source Windows `8a173123c1df76880b4ee4a5d9806cb2a74170a1`, Linux `d59d37259e3ded7cd4a837ffde363053bbae7cd4`, shared tree `433243fd8d60dfc2e8233a42cb4a7c9e03d05e64` and eight same-byte source hashes. Does not establish endpoint ownership, inactive route behavior, receipt rejection or whole-family qualification.

### Batch 163: Public route owner follows actual ordinary SDK lifecycle

A04.03: valid_active and inactive_fixture against route_owner. On both native x64 platforms, the public handler directory identified different active owners for the same handler name. Three ordinary requests matched independent execution traces and completed audit rows. Normal detach removed only the first route; an ordinary call then returned target_invalid without handler execution, while the other instance retained its identity and accepted another request. Test source Windows 9117f92d592f9ea1adf1af8581928267f9da217b, Linux cd1c6446d3611e929f4672491348a66cac1341b7, shared tree 2bbf838fe049d22d3a3007a160263556f4618d45 with seven matching source fingerprints. This does not establish endpoint authentication, receipt ownership or whole-family qualification.

### Batch 164: Positive source identity for real SDK callers

A04.01: authority_record and actual_registration. On fixed ab9780cb, two distinct, active Python SDK sources sent the same ordinary payload to a shared handler. The receiver observed each real source via the public SDK; independent receiver effects and read-only durable audit agreed with the active source registrations and message IDs. Native Windows x64 commit ebf895683bdc4620f1b1b7c00ccffe317ce10bf2, Linux x64 commit c7dbb6b78516d49d3bf1b917c5c827a2010b864e, shared tree 0049b127822b0843c3e0343693aad5ff80f7aed3, seven matching source fingerprints. No authentication or rejection claim is made.

### Batch 165: Independently committed facilities recover on the same instance

M03.02 post_commit for log, c4 and durable. On frozen ab9780cb, Windows x64 and Linux x64 separately recorded the same pre-exit observations and retained them after an isolated Kernel process replacement on the same database and object root: four log identities matched public cold history; one C4 index entry and 8 MiB of physical bytes matched a fresh SDK read; the original durable audit and independent exactly-once execution trace were unchanged, and one new request completed. Fixtures were detached before termination. Windows test commit f410bf2a21fe485609477cc4596aa3b707aee8cb, Linux 57a52e083d484c3de3f81d3d939d243843aefc96; shared tree dfbb75f9856ea3544abdb380aa8640331bfe714f with twelve matching source hashes. Does not cover in-flight or pre-commit activity, a physical power cut, or global atomicity.

### Batch 166: In-flight outcome follows explicit supervisor operation

C10.03 stop/restart contrasted with an ordinary fixture self-exit; C10.04 by_message_id for these three exits only. Native Windows and Linux on frozen ab9780cb. All three original deliveries reached durable Started with an independent handler entry and outbox record. Each yielded exactly one execution_failed audit with execution_outcome unknown, distinctive cause, and no remaining in-flight record. A different active instance processed a fresh ID without replaying the original. No full-frame/drain or race-window conclusion. Earlier attempts are preserved: the first used an unsupported CLI verb, the second targeted an identifier not on the test fixture's allowlist; both were fixture errors, not product failures. No product change. Windows 001d97a777568a8de783571a37e1d6696a0443a0, Linux 940901d41df0fbcb81b87f5036c103d737714a19, shared tree 351d0c574314b7e4b16b7569316e18433e0a1a43 with twelve matching sources.

### Batch 167: Observer history stays separate from durable audit

H08.04 observer / persisted_vs_realtime, ordinary SDK QueryObserver only. Native Windows x64 and Debian x64 PASS on frozen ab9780cb. Twelve actual observer queries exposed their four phases during the original Kernel lifetime; all sixteen actual query IDs remained out of durable audit. The independent SQLite check found exactly sixteen durable fixture-wrapper calls and two real business calls, each by ID. After replacement on the same database, old observer and business phase streams were empty, but the original durable business audit was unchanged; a new business request executed once and exposed fresh phases. The first attempt counted durable fixture wrappers as observer-generated audit; retained as a fixture-oracle error rather than a product failure. No Notify, subscriber overload, dropped-event or full-family conclusion. Windows c073231a85382f7e508c190ffa19abd5b74a42a9, Linux bc5c4b92ae7e894bdebebe739ec59ef691bb141a, shared tree c8629a13a2390f1b730c6b2648bb4a31f9234ed9, eight matching source fingerprints.

### Batch 168: Successive faults during recovery of the same delivery

M07.02 recovery_in_progress / further_failure_then_restore; M07.03 healthy_after_faults / safe_and_eventually_progresses; M07.04 exact_fault_parameters and timeline. On frozen ab9780cb, the owned Kernel process exited after one ordinary delivery reached durable Started with a single outbox item and an independent handler entry. On the same isolated database, startup recovery hit an exact-ID audit INSERT abort, then an exact-ID outbox DELETE abort on the next attempt. Both starts exited with the expected diagnostic; the same pre-recovery state and one handler entry survived each rejection. Once restored, the original had one execution_failed/unknown terminal, was not replayed, and left no outbox item; a fresh business call completed in 0.273s on Windows and 0.201s on Debian after fault removal (45s harness bound, not an SLA). Native x64 Windows 508583b754f124ef1822d6f8ee01692330921cca, Linux ed77bde7af2057f63efe63f099f66b0e00e2d9a8, shared tree a2470865b9935ec5280b94e7c5d6ea001ee31781, ten matching source hashes. An earlier Windows result is retained as a fixture error: an exited process handle remained non-null. No overlapping-fault matrix, COMMIT failure, physical crash during recovery, or whole-family closure.

### Batch 169: Explicit Windows Job opt-out preserves the host Job

J13.02 windows / false / documented_limit. On frozen ab9780cb, default and opt-out domains each registered and started one ordinary descendant. On Windows both remained in a Job, but a read-only [immediate Job membership query](https://learn.microsoft.com/en-us/windows/win32/api/jobapi2/nf-jobapi2-queryinformationjobobject) proved the default domain and child were in a nested Job without the Kernel PID, while the opt-out pair remained in the enclosing Job with the Kernel PID. No outer Job was changed. On Linux, both specs used the normal isolated process group; this is a configuration control, not J13.03. The four owned trees were reaped on explicit detach, checked with existing process handles before harness cleanup; removed routes rejected ordinary calls and unrelated business continued. An initial generic Job-membership check could not distinguish nested from outer Job and remains an infrastructure/oracle error. Native x64 Windows 8c94f9a5227a38cc4bd790ff783f0807cab3bc6b, Linux 525c56ba9d8f9ad1115207d0822a59d7783c1e19, shared tree 01da5f73f56cc87b99245376a4035f766b3a23bd, six verified source hashes. No abnormal-exit guarantee, macOS, escaped process group, or whole-family closure.

### Batch 170: Terminal write failure while the source is unreachable

D13.01 persistence_failed / receipt_unreachable; D13.03 local_feedback and restart_audit. The receiver was independently in Started with one outbox item. The original SDK source was detached, its owned process and public route were absent, and the outer caller failed before the target gate opened. While the source was still absent, the target produced exactly one effect and an exact-ID audit INSERT abort gave a public Observer diagnostic for the same ID (persisted=false, prior status completed, outcome unknown). Durable live/outbox state was unchanged and no completion was written. After removing injection and restarting the isolated Kernel, the same ID acquired exactly one distinct restart-induced unknown terminal audit; the unpersisted diagnostic was not misrepresented as durable history. The original was not replayed and a new ID completed. Initial fixtures on both hosts rejected hyphenated Observer labels; raw records retained, not product failures. Native Windows 7fc968c3001526faca398657fb8b3bbe66b724d7, Debian 0aeed9e84eff710986a2c8bf90a9a8acc2c704d3, shared tree 9e9ff64cc9d6c17e3878b9731b4c03c9cdc1fc29, twelve verified source hashes. No same-session retry, COMMIT failure, or whole-family qualification.

### Batch 171: Native Kernel resource trend during bounded traffic and drain

M08.03 rss and handles_or_fds across baseline, periodic and drained samples. The one isolated Kernel process on each native platform served 300 warm-up calls and three epochs of 1,800 public SDK calls (up to eight in flight, fixed Durable/Volatile/Ephemeral mix). Independent sender/worker/terminal journals reconciled all 5,700 IDs; the 1,900 authorized Durable business audit rows were counted separately and live/outbox returned to zero each round. Sampling used Windows process working set and handle count, or Linux VmRSS and descriptor count; managed child processes are not aggregated. Periodic snapshots were bracketed by terminal counts strictly between epoch start and end. Predeclared deltas: peak up to +128 MiB/+64, drained up to +96 MiB/+24, later drain versus first up to +32 MiB/+8. Native Windows samples [92, 90, 89], baseline [13320192, 118], drained [[19423232, 118], [23736320, 118], [23609344, 118]]; Debian samples [439, 427, 390], baseline [14696448, 31], drained [[20320256, 31], [23207936, 31], [23695360, 31]] (bytes and counts). Native Windows 85f768865035bf8ad5c9a1b4dbb691771c789a5c, Debian 0b10baeaf31b0db73e850292e788d7003de78200, shared tree fca7b0dc44ea4ac0edbbbd8dc98c199bf631f517, 6 verified source hashes. This is a bounded resource sample, not CPU saturation, clock manipulation, a leak-proof guarantee, or a queue/thread trend. No whole-family qualification.

### Batch 172: Live database owner excludes offline index maintenance

A09.02 offline_index_maintenance / running_kernel. Created three controlled records by SDK, with pending expression index work for the same key in both params and data. An actual offline rebuild against the same database while an independent Kernel process owned it failed with the exclusive-owner diagnostic. The original controller remained reachable, public storage queries still returned the exact expected rows, and independent read-transaction snapshots of the tracked table rows, schema and index-field registry were identical before and after denial. After confirming the original process exited, the identical offline command succeeded, built the two targeted expression indexes without changing the rows, and a fresh Kernel returned exact matching and non-matching results. This is not alias or concurrent-startup coverage and does not complete the family. Native Windows 34816a8ea96115ae32994dae86acf4be1a36f7c4, Debian 6d34d771cf89e4af7d69c5b4d17664fecef5c022, shared tree cc2eca21fcf5c1976459ac3e08b1524a71564d8b, seven sources verified against Git.

### Batch 173: Canonical database spellings share one live owner

A09.01 same and canonically_equivalent / active_instance; A09.03 forced_exit / after_release. Verified two normal spellings identify the same file via the host file identity check. Held a genuine ordinary Durable request at its target after independent entry, persisted Started and one outbox row. A second Kernel process using either spelling stopped with the exclusive-owner diagnostic while the original answered control pings. After each refusal the exact-ID in-flight and outbox rows were unchanged and no terminal or target effect appeared. Opening the gate produced one effect and one completed audit with no outbox remainder. After verified forced exit of the isolated original owner, a fresh owner opened the alternate spelling, served a distinct request and preserved the old completed audit without replay. Native Windows de5bf890e46f29d61b7fe6d117b0a5ef8f070629, Debian 82abf1f85887987c9b45c8e61602d172bc0bd503, shared tree 06d8d3473c9b8f5ab9c16386f6b76e72a49522b2, eleven sources verified against Git. Does not cover symlinks, graceful exit, an in-flight owner crash or a full family.

### Batch 174: Repeated owner-local delete preserves the peer object

G01.04 present and repeat_absent, using the Python SDK with implicit owner. Two fixture domains created distinct files at the same virtual path. The first delete returned deleted=true; a distinct completed request returned deleted=false. After both, the caller list and get showed absence (object_not_found) and the independent ledger and file check confirmed removal. The peer retained its original index row, physical bytes and public read. Native Windows c01714640dbc2ca4d48260a0f95d549367cb1306, Debian 3e20d8d38ea80923a7125a6adb7e52a3e983f862, shared tree 5bd5dba0438c3e23b048e07fb8556a2934ea6edb, seven sources verified against Git. Not a concurrent delete, a restart test or full family acceptance.

### Batch 175: Sparse and dense storage pages across physical index states

F12.03 sparse/control_dense across absent/present; F12.04 initial/deep across sparse/dense. For 800 frozen rows, paged through all 80/720 ordered matches in pages of 20; the final page skipped 60/700 matches. The exact independent comparator and result rows agreed, unique receipt IDs were verified, and the physical row snapshots stayed equal. Offline maintenance built the field and order indexes; before and after, physical index existence and storage contents were checked independently. Across 80 public queries per platform, largest end-to-end probe time was 83.9 ms on Windows and 103.3 ms on Debian under the predeclared 3000 ms ceiling. This measures CLI fixture plus receipt trace, not SQLite-only latency, concurrency, or production scaling. Native Windows 6e968ea2bc008b61195582817b758d9483af295a, Debian e3400d991b5d04fa05693146bd7b50091fc63a20, shared tree cfb8b3a1a1c6b778eb5fb6cd37a31bccf3213f02, seven sources verified against Git. No whole-family acceptance.

### Batch 176: Native Kernel thread count and persisted pending work

M08.03 threads and persisted queue live/outbox across baseline, periodic and drained samples. The Kernel served 300 warm-up calls followed by three batches of 1,800 SDK calls (fixed Durable/Volatile/Ephemeral mix, up to eight in flight). Native OS measurements apply only to the Kernel PID. One independent SQLite statement reads live and outbox counts in the same snapshot. Every sample was bounded by independently observed terminal progress, and each epoch observed nonzero pending live work. All 5,700 message IDs were reconciled against distinct sender, worker and terminal journals; after each epoch both tables returned to zero. The 1,900 retained Durable business audit rows are accounted separately. Predeclared maximum measured pending counts are nine per table; thread envelopes relative to warm-up are +32 peak, +16 drained, and +8 later drains compared to first. Windows baseline {'threads': 19, 'live': 0, 'outbox': 0}, peak {'threads': 20, 'live': 4, 'outbox': 4}, drained thread counts [19, 19, 19]; Debian baseline {'threads': 17, 'live': 0, 'outbox': 0}, peak {'threads': 18, 'live': 4, 'outbox': 4}, drained thread counts [17, 17, 17]. Native Windows d08044fb193cdedf87fed54da9dbb704d845a030, Debian bd888de3c12f81ffae11e89681a577c11f0f92e9, shared tree a78965e038e8875e9f9ebebd1f2a51e1b433e54b, six Git source hashes verified. Not evidence about in-memory queues, CPU/clock perturbation, long-term stability or whole-family acceptance.

### Batch 177: Bounded console diagnostics at the pending-order limit

F12.02 precursor, **not a structured-diagnostics witness**. A known field without its physical order index provided a positive control: one console warning, and independently predicted page order. At 63 and 64 pending entries and through 32 repeats of the 65th order request, the warning total stayed at one; at capacity the exact pending key set remained unchanged. All 111 public storage-query receipts were successful and distinct; known-field and absent-field results still matched the oracle. This measures the captured Kernel console, not a structured Observer event or a promise about rate-limiting across domains or restarts. No formal F12.02 variant acceptance. Native Windows 06674bf8ea09e584340c7021a5b41b84466d5345 and Debian 85167f547477ea376c97a6aef0bdd7ca735abdd9, shared tree 0ae9180246870ffcc4580d929c20e642a88e869f, seven matching source hashes. Run digests (manifest, result): Windows 3ba951d79be943d6af6095f83d97cb9fe3e216fa69c426a5f80300cc86df4246, 23ba0de50a44ab7395e6ac852d004287834636e13799a51204e9d8604855920e; Debian 38f0c45e1e88cb184139d36be1924ba39e631fda28833a8c6cc04b3e69281574, 7f0322a8cf533123d4c3f565bb89a22faaa70c61eef49591ec52abf22c204d97.

### Batch 178: Valid owner write with a same-path peer control

G03.03 owner / valid_owner_admission on frozen ab9780cb, native Windows and Debian PASS. The peer first writes its own 1 KiB object. The primary owner creates the same virtual name and overwrites it twice with different contents through the Python SDK. Every public receipt has a distinct ID and matches the expected owner, list and content digest. Independent SQLite and physical byte checks show a stable primary object identity across overwrites and no change in the peer entry or bytes. No negative admission, concurrent writes, restart or whole-family qualification. Windows 2e2ce20ccb781d288339f9f810421a57ca049d77, Debian 7ac49ce85dd644a9c1349ffeafde4a1cb55138ff, shared tree d5d8116ee851adff2e57a998bef911d00c1912ad; seven matching Git source hashes.

### Batch 179: Two overlapping emitters and independent console controls

H01.01/.02/.03 listed variants on frozen ab9780cb, native Windows and Debian PASS. One public SDK driver starts two genuine distinct-domain handlers; entry/completion barriers and monotonic windows prove overlap. Two independent Durable IDs and matching audit rows identify the producers. Each platform saw ten subscribed records, eight history records that match independent SQLite, two ephemeral records in live only, and two console-only controls in terminal output once each but absent in live and history. No observer-pressure, restart or family-level result. The first Windows attempt with two independent concurrent CLI invocations saw one endpoint return OS error 2 before the second handler entered; preserved separately, attribution pending, not a logging verdict. Final SDK-driven run on Windows 51ca6723d932e71fb8245ed983f3dafe9fa68fa2, Debian aa6f62c59c94c8d630a16872425ecc5e4382e555, shared tree 22e654201f2827a07b958325ea875f25e5660f6e; seven matching source hashes.

### Batch 180: Public attach spec rejection without changing the live owner

A02.02 unknown-field variant on frozen ab9780cb, native Windows and Debian PASS. Both public attach refusals returned invalid_spec without adding a route or starting the marked candidate. The original PID and instance remained callable; five independent executions and their Durable audits match exactly. The corrected positive control started the same fixture, wrote the observed PID, registered, and served. The unknown-field diagnostic names the field. The wrong-type diagnostic for auto_restart only says it expected a boolean, so this tested behavior does not meet the exact-field criterion and is not entered as a passing witness. No boot-config or whole-family claim. Initial runs on both platforms read the positive-control marker before readiness and are retained as fixture INFRA_ERROR, not a product failure. Final Windows 119d4492d45d0945e980687080f80bffbc64e280, Debian c8a0133a1fb6fb514ae4c08f6f28bffe13d53393, shared tested tree d9490f70c362a5f91230acd2b11a8d2ac848af4a; eight matching source hashes.

### Batch 181: Synthetic environment override stays in the intended child

A03.03/.04 listed variants on frozen ab9780cb, native Windows and Debian PASS. Three actual Python SDK child PIDs. Target observed only its specified synthetic override; an existing sibling retained the inherited original before/after on the same PID, and a later independent sibling inherited the original. The test launcher retained the original before/after. Four independent process records, public receipts, and durable audit rows matched by distinct message ID. No reserved-key, malformed environment, or family-level conclusion. Final Windows 7d7417d1eb1876fb9a967c933176c46746bce0a6, Debian 9c233ea8b45d33480d6b5dc713912addadd05aee, shared tested tree 4f9bf1aa1b9e426671caad772da8fcea474ae85e; eight matching source hashes.

### Batch 182: Repeated detach keeps the target absent without disturbing a peer

J01.01/.02/.03 listed detach variants on frozen ab9780cb, native Windows and Debian PASS. First detach reports a running target removed; the actual PID exits and route disappears. Repeat detach and detach of a never-attached name both report documented unknown_domain with no new domain or route. The unrelated peer keeps its PID and instance ID and serves throughout. Five independent executions and Durable audit rows match by ID. First runs asserted a successful no-op instead of documented unknown_domain, so those retained failures are fixture-oracle errors, not product failures. No other lifecycle operation or family-level claim. Final Windows d05a1a62145f89fbccaed7ac2950e6ee039af968, Debian 6c8c81b8aee12f2e4d764f812f0f3eb6dd4ebb0d, shared tested tree a9888397e93de8f3f25bdb504bf7e05672c9514e; eight matching source hashes.

### Batch 183: Full typed discovery agrees with accepted SDK contracts and executed calls

B01.01–.04 listed Python variants on frozen ab9780cb, native Windows and Debian PASS. One version-1 handler then a detached/reattached version-2 process with two handlers; version, purpose, schemas and examples matched the full catalog. Four accepted calls matched the independent handler entry trace and persistent audit by distinct ID. A valid message type sent to the wrong handler was rejected without entry. No Node/Rust, rolling update, or whole-family claim. Final Windows de7ae725d56a69b7c54a7bd24c4259e72f30bc63, Debian bf7c43ec7cb433e05b6855f4c43e7f2f194b156d, shared tested tree 7a8057afcf53a6f1f49f2b698288e092da6f15c4; eight matching source hashes.

### Batch 184: Document-local references and their ordinary no-reference control

B04.02 listed Python SDK variants on frozen ab9780cb, native Windows and Debian PASS. A direct local reference and an acyclic shared reference both registered with the same legal example as the equivalent no-reference control. The full catalog preserved each declared schema, and three real calls preserved the integer through handler entry and response. Three distinct IDs matched the independent entry trace and persistent audit. No invalid reference, complexity, network observation or whole-family claim. Final Windows c77331e1a04112ec050163be9dc00ea8fae30b04, Debian 68c14923df3209a3173a2a36a5003487c8427d5d, shared tested tree 5738cd64cc01b39e52649bb7ac231cf42aaeb01b; seven matching source hashes.

### Batch 185: Declared JSON values survive Python handler delivery

B05.03, frozen ab9780cb, native Windows and Debian PASS. A public contract admitted an object, integer, explicit null, and string. For each real call, the independent handler trace retained the value and its JSON type, the response agreed, and the durable audit matched its distinct ID, target, and completed status. No claim for omitted or rejected data, Node/Rust, or the whole family. Final Windows 3a430719917a8f4236084451fb839c7961d47e83, Debian a69be8e9e148c0b270f254991edb940991c2ac2c, shared tested tree 39e7852e0cb9a457f969fa021adf6e8fc041cabf; seven matching source hashes.

### Batch 186: Python handler exception cannot become a successful receipt

B06.02, frozen ab9780cb, native Windows and Debian PASS. A normally admitted Python handler entered once and raised its synthetic exception. Its public durable receipt and independent audit both recorded execution_failed, the receipt contained the handler_exception diagnostic and no success payload, and the separately admitted control completed. The independent execution trace and audit agreed on both distinct message IDs; the trace is an entry witness, not evidence of a previously committed business write. No prior business write, cross-SDK, or whole-family claim. Final Windows 70b429d803350f9f3a31d2c5cda961896c691ba4, Debian 0560eb44037bf4508c55411680b95068ffb89028, shared tested tree ca6721d9bd3cbebe958fc2b90dc228e3405806d3; six matching source hashes.

### Batch 187: Explicit business refusal preserves the authoritative result

B06.01, frozen ab9780cb, native Windows and Debian PASS. Reused delivery_policy_trajectories unmodified rather than creating a duplicate case. For Durable, Volatile and Ephemeral, the real Python SDK target's explicit synthetic business refusal preserved execution_failed and the exact marker and reason in the original receipt; the independent observer, entry and effect traces agreed by distinct message ID. Each policy had a separate success control. The matching Durable audit retained the same status and JSON payload, while Volatile and Ephemeral had no audit for these IDs. This is not the unhandled-exception or invalid-success variant, not another SDK, and not a whole-family claim. Windows 6d121617c3847ab2c5d94f0921b026bf7721d445, Debian 7f9ac0ce608b3ceaa4eb3d285096ef9821755bdc, shared tested tree 3ce198ddb41bc6528bab5edc0f2cf4ebcbf71ecb; six matching Git source hashes.

### Batch 188: Instance-local sent and terminal counter deltas

H12.01 and H12.02 partial, frozen ab9780cb, native Windows and Debian PASS. Reused observer_instance_counter_deltas. Five first-instance samples and three after a real host replacement gave six adjacent intervals where both counters incremented by one matching separately witnessed execution. A different instance ID and lower fresh sent baseline separated the new series from the old final sample. All eight unique execution IDs matched one completed durable audit row apiece after restart. This does not qualify throughput, event loss, concurrent sampling, another SDK or the whole family. Windows e5d268dafd3b23f47321ecfbde48b74429068fc5, Debian 57a81bd5386f7b5065701aa7287f6043c82f5422, common tested tree 157fd75871d6a88dd2d797ff97fed11fd7727502; seven Git source hashes matched.

### Batch 189: A failed rolling candidate does not replace the observed active generation

H10.03, frozen ab9780cb, native Windows and Debian PASS. Reused observer_lifecycle_snapshots. A real rejected startup candidate never replaced the active old generation in the subscribed snapshots; the old handler still answered. Successful rolling update and detach gave positive controls on that same stream. Three independently observed execution IDs matched three completed durable audit entries. This does not qualify dropped/delayed events, full query equivalence or the whole family. Windows 0afb378cb03a46f75ddbbc2876436bda9e426eba, Debian d01b9bc6c6e44694f5f799248d626936780cce8a, shared tested tree 12b8ac2ce6b02085853909df9a6f4ef049a80e40; seven Git source hashes matched.

### Batch 190: Log-history cursor after new records and changed filters

H05.02, frozen ab9780cb, native Windows and Debian PASS. Reused log_history_cursors. Four newer logs were imported between pages. The original exclusive cursor traversed exactly the eight original rows against independent SQLite history, without duplicates or omissions; a fresh query saw all twelve. Four changed filters at the supplied cursor matched the SQL oracle. No simultaneous read-write stress, byte cap, spool transfer or whole-family conclusion. Windows 7f7af55ea3b193d97f531cf54cccabf853710d45, Debian b039d64b9ebc7e665daa326ab0de896573a1491f, shared tree 3faa10be9eca8fe5b2d67c956bfb8022cbf4a9e6; seven Git source hashes matched.

### Batch 191: Handler discovery projections and typed diagnostics

B09.02–.04 and B10.01–.02, listed variants only, frozen ab9780cb, native Windows and Debian PASS. Reused handler_discovery_views. Business directory routes agreed between the CLI and SDK; given the same type filter the CLI returned one detail, while SDK preserved the three-message contract. Three valid nonmatches returned empty and four invalid values or types returned explicit diagnostics. Discovery did not execute business examples. The later explicit business call was verified by its sole fixture entry and matching durable audit. No offline CLI, inactive projection, invalid combination, help or whole-family conclusion. Windows f30cc6c0ff308cf72396fedd4b4a4402221aae12, Debian 8c5065585d3b108a0b0105b5801335d9172ce03c, shared tree 396b935fb566274936e3bcdb29b87ac46a26dfbb; eight Git source hashes matched.

### Batch 192: Observer history filters by exact business message ID

H14.01 message_id, frozen ab9780cb, native Windows and Debian PASS. Reused observer_history_eviction. The old and fresh independently executed IDs each matched exactly four ordered observer events while retained, with the expected target and one completed audit record. After 2,600 separate successful requests the old ID returned no observer events while its durable audit still existed. No claim about target/source-domain filtering or whole-family qualification. Windows c56f7632f9932402ea861799e28cd9876deb7b62, Debian 71f896b722e73fe5a1fc77e2a9858df61bf9be06, shared tree 7fb792d81d47fa434b4bbfd2acf1e5b8c7ee442e; seven Git source hashes matched.

### Batch 193: Node Observer filter key spelling

H14.03 Node snake_case and camelCase_negative, frozen ab9780cb, native Windows and Debian PASS. Reused node_observer_parameters. Correct keys selected four ordered events for one independent business ID; the nonmatching snake_case ID and source returned zero. Wrong camelCase filters were ignored, not rejected or translated: the same eight events as a target-only query were returned for two independent executed and audited IDs. Node entry canonical SHA-256 d304b974509fe724f038a013a49d2f91dcb3acf645550e6c327fe2af8f5206b1; Windows 02838c9ce349c69bf032f7b30e1453e1406dd77a, Debian 3d34e1f83b78b6da59facd8e86dc23af2991b9b8, shared tree 8b2d685f5f8963606d04d226ec210796d604962a; six Git source hashes matched. No whole-family qualification.

### Batch 194: History log byte budget and intact cursor pages

H05.04, frozen ab9780cb, native Windows and Debian PASS. The 2 MiB budget split three 750 KiB log messages across 2+1 intact rows; the exclusive cursor and all content digests matched independent SQLite. A single over-budget row returned an explicit query error with its row ID and the budget, and a narrower query still returned the original first page. Not an exact-boundary sweep or whole-family qualification. Windows 6747fff7aee1a414d84003e3597a237878ce522d, Debian 45aa015dd10474310e180e1209ae6b6775913ae2, shared tree 9a8401b7ce68e6c0e36ca0c07fa611cb42c1f867; six Git source hashes matched.

### Batch 195: Log spool retry at cursor write and cleanup

H03.03 cursor_abort and cleanup_abort, frozen ab9780cb, native Windows and Debian PASS. Before cursor commit both the history row and cursor update rolled back while the spool held the record. After commit, failed cleanup left one historical row and retained spool data; retry drained the spool with no duplicate. Final database and spool integrity passed. Statement faults only, not crash or main-insert abort. Windows 4f6ee4f5683c0bc11d47a4abf537a4711fa498a8, Debian ee1a26cee100b149c931b7ba4f9ec61b849f1c5a, shared tree 6a0778c0afc57ec13be0d1cd5788407baa261ecc; six Git source hashes matched.

### Batch 196: Fresh Observer stream after Kernel replacement

H11.03 kernel_restart/fresh, frozen ab9780cb, native Windows and Debian PASS. Restart created a second stream with a fresh revision baseline; snapshots did not return to the old stream. The old domain route rejected before reattach and subsequently became active in the new stream. Existing old-process and recovered-process health results matched two completed SQLite audit records. No queue saturation or artificially delayed event claimed. Windows 545c7046f84ddb87637bbbc2c45a1bc3dfff38af, Debian fd13a5e4b76fd4dbe707b8b5e3b8dbc251a31e85, shared tree 1767cee97e029dd8fca5e543c7e56cb7702cfe0c; seven Git source hashes matched.

### Batch 197: Observer default window and upper bound

H14.02 omitted_100 / actual_1000 / above_1000, history larger than window, frozen ab9780cb, native Windows and Debian PASS. Of 280 independently reconciled durable requests, the Observer query returned the latest 100 entries by default and exactly the same 1,000 entries for limits 1,000 and 2,000. Default results equal the final 100 of that capped result; event IDs are ordered and unique, and each returned business ID and route agrees with the durable audit. This tests query limits, not subscriber-queue loss. Windows 8da256f408be29c695e77aea3035efa3a7577ebe, Debian 4c5376f5478d3653a56cef41b61c56c6d5296f0c, shared tree a145cc93a2b2ed027034556c61301a35bd2d57c2; eight Git source hashes matched.

### Batch 198: Stored JSON error and recovery

F11.01-.04, frozen ab9780cb, native Windows and Debian PASS. On an isolated fixture, valid JSON null remained readable and patchable; truncated data or params produced a row- and column-specific error rather than null. Patch and offline maintenance did not modify corrupt records. Explicit replacement or upsert restored exact data and offline index rebuilding then succeeded. Verified SDK and CLI traces against the final SQLite rows and index marker. Windows 3a170009d3d0d80f3076bbd65eb45f06e780cb6b, Debian e721cea669560641deaccecd44c159f63ec91ec9, shared tree be310a1067582592219c85c3809086613b705adb; six Git source hashes matched.

### Batch 199: Same SDK sequence after Kernel replacement

C06.03 restarted/same, frozen ab9780cb, native Windows and Debian PASS. An isolated Kernel was replaced after normal domain detach, retaining the same database. Same-name fresh Python SDK domains reused the ordinary first sequence number, but their message and logical IDs were distinct. Two independent handler entries/effects and two completed audit rows matched; the original audit row survived unchanged. Preliminary infrastructure attempt used an incorrect zero-exit assertion for a harness that explicitly terminates the isolated process after detach. No interrupted-write, replay or graceful Kernel shutdown claim. Windows 40eeddda716e280c8c070839591acf22fc905b4c, Debian f0dfeb58884b164bcdf403d064806f03c48da431, shared tree 41484fb564c7238ab831d57aa8805e8e987fd84c; eight Git source hashes matched.

### Batch 200: Public observer query repeatability on a fixed history slice

H09.01 query_observer/many, frozen ab9780cb, native Windows and Debian PASS. Four distinct public SDK calls each returned exactly the same 1,000 ordered events from 280 completed business calls. Independently matched event IDs to the business audit and checked separate query lifecycle receipts. Eight Git source hashes and both tested trees match. Windows c0a6a3d9e97f4eea72973ca8ddd07d7dea0fd838, Debian 43be01fd27289e2124a3552e91e96affea507b27, shared tree 5dd353d89e83441a2f74dde7576b12dac39894ed. The independent verification initially expected seven source entries rather than eight including the registry; corrected the verifier against the retained runs without changing or rerunning the candidate. Repeated runtime queries, independent subscriber visibility, byte amplification and disk delta are not covered.

### Batch 201: Observer query results are delivered only to the caller

H09.02 actual_caller and unrelated_subscriber, frozen ab9780cb, native Windows and Debian PASS. A public SDK caller received exactly the ordered 1,000-event result. A distinct native SDK process observing the same Kernel received four lifecycle events for that query, with only the count on completion and without a matching receipt or returned events. Its own independent request produced a genuine receipt on the same connection as a positive control. Nine source hashes match. Windows f9dd5f81a4919065f4eaabbe1345e32592e9db51, Debian ac1854d6d8537e10ef1dc4f9096ca334bb5f1baf, shared tree 6bad545f5abb257c69fcafcf323f42554c5fd524. No runtime query, stream saturation, byte amplification or disk delta was tested.

### Batch 202: Observer size and disk deltas against a small-result control

H09.03 ordinary_control/large_return × byte_shape/disk_delta, frozen ab9780cb, native Windows and Debian PASS. Four public SDK queries returned 4 events each and four returned the same 1,000-event slice. The measurement interval began after the arming handler’s durable receipt. A different domain recorded only the four live lifecycle events per query.

- Windows: result JSON 1,469 → 347,188 bytes; lifecycle metadata JSON 1,964 → 1,967 bytes. DB and WAL file-length deltas both 0 bytes; page count and SQL dump digest unchanged in both phases.
- Debian: result JSON 1,468 → 347,136 bytes; lifecycle metadata JSON 1,964 → 1,967 bytes. DB and WAL file-length deltas both 0 bytes; page count and SQL dump digest unchanged in both phases.

Independent readback verified source hashes, query result files, observation rows and absence of query IDs in the durable tables. Windows 4f3c487e6ef65da9f2353424bf49ed5f07c5809b, Debian c4b682709f2b3c0055acb148dbca1fbceb44c4c5, shared tree 1e1728885e73663e6dd323eb81587556f853b2b7; nine Git source hashes match. Byte measurements are SDK-side UTF-8 JSON, not IPC traffic. File lengths alone do not measure transient I/O.

### Batch 203: Subscriber and independent runtime query agree after detach

H10.05 after_quiescence with post_transition_stream and independent_query, frozen ab9780cb, native Windows and Debian PASS. After a failed candidate, successful replacement, and detach, three separate public SDK queries per platform matched the snapshot's generation and status for the four remaining fixture domains. The detached worker was absent from both sources and its route rejected a new call. The subscription revision did not change during comparison. The querying and subscribing processes had distinct PIDs.

Scope is the managed fixture domains; the CLI adapter's transient invocation domains are not part of this projection. The initial harness compared the entire stream to the fixture set and included an invocation-domain row; another attempt omitted a Python import. Neither attempt supplied product evidence. The passing runs do not establish visibility during cutover, completeness of intermediate notifications, or an exact drain cutpoint.

Independent readback matched raw snapshots, all six query responses, worker execution records, no durable entries for the query IDs, and eight source hashes. Windows b9a94c011eb717d57b4e71b0b8dbd0bde79c8deb, Debian d333d79248ba63f2eee3a4a7461a8299ce9fc9c4, shared tested tree dca70950113e08e7a3538352a766fd99d68e3521.

### Batch 204: Repeated filtered SDK runtime queries with a populated observer history

H09.01 query_runtime/many, frozen ab9780cb, native Windows and Debian PASS. After 280 durable business calls populated a verified 1,000-event history slice, six filtered public SDK QueryRuntime calls per OS returned the same domain, instance, PID, status and routes. Before/after reads matched; filtering to a second running worker returned its distinct instance and PID. The control-plane listing corroborated worker status and PID. All nine query IDs per OS had ordered lifecycle observations and no durable audit, live or outbox rows. This covers a fixed topology and filtered worker projection, not changing runtime counters, concurrent lifecycle activity or other documented read operations.

Independent readback verified both artifacts, the query payloads, lifecycle rows and nine exact source hashes. Windows 77ece8ae044b0aabe8114e9b30375459ea816ddf, Debian ce32bdc62328f9ca75b376905e95e301fa5d7f7e, shared tested tree 7c9d8d22532b94d4af6d759815be37f4e82ed9f4.

### Batch 205: Initial observer image and managed-domain listing differ

H10.01, after_existing_domains, frozen ab9780cb, native Windows and Debian. The strict equality probe returned FAIL on both platforms: the first SDK snapshot had the two expected active managed domains, plus one internal invocation identity in spawning state. The control lists taken before and after subscribing agreed on the worker's active state and PID; the post-subscription list contained exactly the two managed domains. No business CLI call occurred before the snapshot. The discrepant identity already had the first revision in the stream.

Source attribution on the frozen candidate: InvocationHost::start attaches an in-process caller, including with --headless; Router records attaching it as Spawning. The Observer snapshot takes the Router state image, whereas control list reports supervised domains. These results establish the view difference, not that their scopes are contractually required to be identical or that a process launch failed. Resolve whether the internal identity should be excluded from public domain state or represented separately before setting a qualification verdict. No H10.01 completion, no new family coverage. The ordinary lifecycle case has not been changed to require equivalence.

Exact comparison probe: Windows `905ae844c49df54e1ee1052f64abaa17b5825aea`, Debian `a17d87c1d19156ebbe1aef4ebe2545ea4e97971c`, shared tree `58b37511081c81098af8b27c1e41ae80124c878a`. Eight source hashes and both frozen artifact manifests were independently checked. Raw records remain private; SHA-256 fingerprints:

- windows: manifest.json `9a13116be2e65562cda49518e43f0b84fbf8831b746ffd320b56ec237ac77bb6`, results.jsonl `4352392b803147e4d3b6056f34d4b5a239360034122dc3b3b040766613465d67`, lifecycle-snapshots.jsonl `abc79175636e59ed1a29c5e0be689de2799da6308f83843328a015859b44f52d`, client.jsonl `da83313ba08d7e99b16e08fabe5c4cc177f7618d7a7676d35675217d0296e7d2`.
- debian: manifest.json `dccf29b3146990e258df95a6d499ece3af7b3ba65028fae3fa47566c18aa607f`, results.jsonl `5e92749d55dc5fd977e5499cd439af133f4a2a2267fb25ac1dbe0ce2c35dece7`, lifecycle-snapshots.jsonl `4c2f034e3a4ef1d4f9613331a819c3cdc75cb9aaa571c0132fc3e7b84148a087`, client.jsonl `c581c23c7ba2e4a74f14912a5d680dbbd400f31c832059bdf19b75718c578c6b`.

### Batch 206: Corroborated explicit stop

H10.02 stop, frozen ab9780cb, native Windows and Debian PASS. A public Python SDK StopDomain succeeded after a normal peer restart. The independent event subscriber and public QueryRuntime agreed on the stopped state and unchanged instance generation. The native process exited, its route stopped accepting work, and an unrelated running domain still served requests. One explicit stop per OS; no claim about concurrent operations, other transitions or whole-family qualification.

Windows `8284a6bce2a588ab709d14af949f0c4c58e54d35`, Debian `619fcb21309b2465fd334cbdbf7b9e3516cc52a3`, shared tested tree `ceda6c8570a7d03ce98f8eff418483a170576196`. Eleven source hashes and both frozen artifact manifests were independently checked. Supplementary raw-evidence SHA-256 fingerprints:

- Windows: query-stop_before.json `10510c056c92a8f53af163cd029d1fa250ab8bd366b9a2e651ae5a0fa33b7b26`, query-stop_after.json `8f644c08b15869def0399bef8e672e6c8770af93fbb3c2099adf0189078f1a63`, query-peer_stop.json `4e6bd6a66d18970a53e48921a7aefa61195baaa9b381b4f3136135a9e79bcb74`, lifecycle-snapshots.jsonl `1c6a2d3eb977cb355d7aa046572fa0b4498c7c13a481f9b60e0d24ccb093ed52`, client.jsonl `a8d9fc3b64fa6c28a684b6e3d406fe8a050566e49acdc0606c7e502f8543cc7d`.
- Debian: query-stop_before.json `df2b2621ea0d662054319214b919231cfebfe55f95fbff0e773c4723d5550b3c`, query-stop_after.json `799cb8c26d8b4bf8db15ba92fb4045625b546775cf0764cd99aeac92af6da507`, query-peer_stop.json `9cf2c8a39f1bfe6da78914a87b907052d9803dfc30a06c22523ec40b7038f577`, lifecycle-snapshots.jsonl `edf25ff207bde58b8062b42d5ef2642c1cca42c19689dd7278259ca416a26265`, client.jsonl `f29645b8406359ef8f944766031513012ba8b159ef0451b0b4aa2b84838a5fd2`.

### Batch 207: Fault and auto-restart with independent runtime corroboration

H10.02 fault and auto_restart, frozen ab9780cb, native Windows and Debian PASS. The disposable child exited once; in the configured retry window, the original PID was gone, the same generation was faulted with no route or process PID, and a public business call was rejected. After the automatic restart, the observer stream and filtered SDK QueryRuntime showed a new active generation, matching the new live PID returned by the restored health route. This does not cover contention, crash loops, observer saturation or a performance SLA.

Windows `d3eb4d43480ea5211446ff19f89a3f89222bcbe2`, Debian `22867c8b72d521c1bf2f4096d580fa1898dbd611`, shared tested tree `ffe9926361fd612ffb272bee6ed8c640a9ef51b9`. Nine source hashes and both frozen artifacts were independently checked. Supplementary SHA-256 fingerprints:

- Windows: query-auto_initial.json `7973c2745de8251adb8d60ddc210fa593430ec8dafefea71ffc484dc2161e47e`, query-auto_fault.json `2d8ea4b5980c6aff41ace75cc8ecabdb854aa1f6ef9253224f479ce1e8fcedb0`, query-auto_restarted.json `58704820c025ee714e7e3222564d2160aba4e0755d57ecea2f60a7c686268a61`, lifecycle-snapshots.jsonl `9b905c24239735d7e48b49fd591b0fbf250b576f0862c53afc7b742a9cafe72a`, client.jsonl `5c6b5a20a5c75c32f05bf8468976d18d277708b3d5f9892d66a248e77d03da46`, flaky-exited `36b85e2dfc8a46750d5737eabd5f9ea9b8cd206e3d78527070de302c4b8fba65`.
- Debian: query-auto_initial.json `d58a0c7562fe9b2acb66960ba11c41fe786702b39a256bf315e5dbe6558c5984`, query-auto_fault.json `857cbe75f6679268b7d8ea2a06da89e70fdf0c535ffa31932359adf8d56c3627`, query-auto_restarted.json `ff6b7ddb71650ed24253c57bfe05e08ecfb76fa1c536ec012017a61d5c96b996`, lifecycle-snapshots.jsonl `de8af1d48375f917e9489bfd6970dd678cd3bd0ae8d6b87f4f36c5d088234bef`, client.jsonl `51a8850d7f9548abeef941732d1f82cabb7023f2cebf34598f8cee1164075fcf`, flaky-exited `d18746f45732b52070e1002ea06d72048f197bd3342fe13e3390c6fdffcdc522`.

### Batch 208: Registration and rolling-update outcomes independently corroborated

H10.02 register, roll_failure and roll_success, frozen ab9780cb, native Windows and Debian PASS. Before registration the existing subscriber and filtered QueryRuntime had no record for the worker, and the business route rejected the call. After registration both indicated the active generation with a live process and working route. A startup failure left the old PID, generation and business route serving. A successful update switched to a new live PID and generation, the new business result was visible, and the old PID exited. This is not evidence of concurrent cutovers, every failure mode, transient-event completeness or whole-family acceptance.

Windows `3ab38cec825ead3abaa82dbc9c56be00671433ec`, Debian `2da4af9c60f1f549f445af05b644e2556af8ae53`, shared tested tree `7112b9654058a907533a0db13bab68a38762c186`. Nine source hashes, frozen binary, SDK artifact and raw records were checked independently. Supplementary SHA-256 fingerprints:

- Windows: query-before_registration.json `f1da28eb0d7c983004ba306a697e8b7609b1bbe0790ddbba4f4f6351a55df50b`, query-after_registration.json `34066aaf81bdf44f90a76bb7c324db8b5352de366dbced9f6d4cf9e3d9baad67`, query-after_failed_roll.json `2c510185ddd4476ac447d809d3dc7e3bf2428c8176038215aed11fdc472bbc59`, query-after_successful_roll.json `91c356d6d70ff4c04277c8b41d5da50b4efe796725ba365390bef1dd6c844285`, lifecycle-snapshots.jsonl `ee9f83c5ba28628991c03f440d3e1cd7f7cd1728bcd5060828389448372a51d8`, client.jsonl `54e83f29742185fc06c45ec32dc9fd63db1478f97d2727ba75940a190141064c`.
- Debian: query-before_registration.json `f1da28eb0d7c983004ba306a697e8b7609b1bbe0790ddbba4f4f6351a55df50b`, query-after_registration.json `1455c9989185f179c04390feaeba43f07bc07b79497b7a4e74d6b5437effe5a7`, query-after_failed_roll.json `776385715d62bfd285cd16cfb5cf92e85c17a94a7664c44d86837068840f8f98`, query-after_successful_roll.json `3b6ad15408ef00c2ccec52e31dc5a58a0617bf33a5e16c339c2a3b600fc03170`, lifecycle-snapshots.jsonl `f23dbc7bd57c3a5bf96963044b57dcfc8c986b8e2f850e23bef4a97427aec5ac`, client.jsonl `6cfe926c7f7072e343310d65ec764a556c8fbb9a7de3497bed95f9c330beca92`.

### Batch 209: Restart policy and finite relaunch budget

J10.01/J10.02, frozen ab9780cb, native Windows and Debian PASS. The same disposable fixture exited under both policies. Auto-restart disabled: no replacement. Enabled, budget two and delay 700 ms: exactly two new PIDs. The exit-request-to-next-start intervals were 879.4/867.7 ms on Windows and 794.7/799.6 ms on Debian. Through two further nominal intervals the fixtures did not relaunch and another route remained callable. The final control snapshot showed no PID in either case; its enabled-path counter reported 3, which is not three actual relaunches. No exact scheduler latency, stop-during-wait or whole-family claim.

Windows `cf44afe1da359277e257fccf51db397075d48bb8`, Debian `fd60613b8f1d0670d5c0e48907f2ed4b229d6d9b`, shared tested tree `f1c762e2bcb011e8658f4d4143f3eafb052f8c99`. Seven source hashes, frozen artifacts and raw records checked independently. Supplementary SHA-256 fingerprints:

- Windows: client.jsonl `b5b59e82e5fb3d170f56f24f14648d7a7f664e0ecff9d3a9d90e48ea43d96766`, noloop-lifetimes.jsonl `890377c79d416f6d8457502d1aa0c0ab2c4472a3ab8af70e764b95089c25ba2a`, boundedloop-lifetimes.jsonl `5db32649790aa29f32627036777e395950838d57fd1ff144dc1441609408debf`, noloop-restart.json `8f2b9c9f4b66ea5087aa7c65e5066a506fec681e7ec270b2c2cfea797e807f9d`, boundedloop-restart.json `0d0e679503dbd7c87432ef269a5c441b7ee841fa84b011a5f0e79d2b93ef82f5`.
- Debian: client.jsonl `edb322a561c2922445500f82688fd72b9d511431718cb69b4845371b49661f01`, noloop-lifetimes.jsonl `a442c581e3fb6d8aed54dda2eeaa86afbae0e768f09b7fc3632ef06f21fa392b`, boundedloop-lifetimes.jsonl `f83f0fc9209ecde0e86bab931b4719ad0066dd936c464344a6dff46d1fdf4c01`, noloop-restart.json `1c896ad7fd8a5b52a06b552598d6e29a6089e19c3425db621474a67d090b5acb`, boundedloop-restart.json `31f641685184532469489a448ac3e0e0535be7fb4ae063e5fac986b002d8dd76`.

### Batch 210: Explicit stop during a pending auto-restart

J10.03 explicit_stop_during_wait, frozen ab9780cb, native Windows and Debian PASS. A short-lived managed fixture exited and entered Faulted with no live PID and the restart counter at one. The public Python SDK StopDomain completed during the configured 4.5-second delay. The retained domain stayed Stopped with no replacement PID after the deadline, with 27/30 control snapshots for Windows/Debian and the business route rejected before and after the stop. The SDK stop was acknowledged about 85/151 ms after the fixture's exit-request marker, not the exact scheduler timestamp. This does not exercise stop racing with failure handling, nor make a whole-family claim.

Windows `cecd5c332607da0ae354cd86029f47443053704f`, Debian `f7d5d5252cd7183e1e6fb992d0b5255bb6648054`, shared tested tree `863b6793db6dd6b351499fbd4a81a1f0ff6a64f4`. Nine source hashes, frozen artifacts and raw records checked independently. Supplementary SHA-256 fingerprints:

- Windows: stop-during-wait.json `848b63547ad33d81f2809cce413da8a2a5abcb5e5a9d84a91a90b96ee2b3ca32`, worker0-lifetimes.jsonl `b22d025a4a859f008c90e9e9df8944b757f55e1ecba10e2f182655ae26dfc60f`, worker0-restart.json `232e2cb3c114198c0ec891949ea886f3d70dcfb00df7108f9ca5641d74137b38`, client.jsonl `ed4116eeb2182ddf0b47f2f7f4cf9ae0d24ebbc5fe50e7a22ddf8a880e49a0a9`, noloop-lifetimes.jsonl `743153c0aebc1cfe66750957afb126021783f9c3270070fecd27b333aa6ce26b`, boundedloop-lifetimes.jsonl `46f5e902d29db2300dc1cc0c4c4ad808223d5a2600d76f5fe4099057cc94a275`, noloop-restart.json `9a90297adad95e12f1925434eea14ce9c423a369eba8b591d7479b24d444a20d`, boundedloop-restart.json `4842b898b56203b81ca03d54b68b7c545689037a31bcea14208d725406b978a7`.
- Debian: stop-during-wait.json `9d6b5e87feceedddb0bc136adda175c7482d664788a86cb8a8d912835c6a9ec7`, worker0-lifetimes.jsonl `9ce91aa9cc266ddeb3e2cc5207869e9d280e57b724742e7938c44ac863aa2438`, worker0-restart.json `86dc52d80e120d769c5a1571e2cedeb85b1872f2b234bab85d520acea4723788`, client.jsonl `3b7e9d297b7a832d7f7af1c9ecc98eec951021937965f5bca9a35a8a3d66e49f`, noloop-lifetimes.jsonl `3bcd2c6d3e06ca4c9eb26e2fb49223bb947f6f0a70e4b69b5935031bfc787e6f`, boundedloop-lifetimes.jsonl `8be5b9a8e3eb5279a8b359bc0e47bc7ae2eb454a06ab54cc40cfba5cb511c23e`, noloop-restart.json `bd75c73c6dd47450845d5c3e80920b44a6aff6740ce000cdfb3387fade5d354c`, boundedloop-restart.json `0d17aaea4960f646b56584b7f5b5fe896812861b2dc5924cc83c44e953d49a86`.

### Batch 211: Duplicate attach preserves live process and route generation

A02.03 duplicate_name/existing_instance, frozen ab9780cb, native Windows and Debian PASS. The same valid attach spec was refused while its name was in use. Independent native process observation, handler directory instance, control list, live calls, and retained SQLite outcomes confirmed that the original stayed live and served both calls; the candidate entrypoint had not run. After explicit detach, the same candidate spec started a replacement with a different PID and route generation and returned its own marker. A single sequential duplicate and positive control per OS, not concurrent attach or whole-family qualification.

Windows `be7eb8df99733fe4797ad5fa36f2307f06b388b4`, Debian `8c20f8bcf8ebae61c47b71c1443494d9f718d08b`, shared tested tree `d4c199ac16a0fdb4929d52e8612bbe068985985c`. Nine source hashes, frozen artifacts and raw records checked independently. Supplementary SHA-256 fingerprints:

- Windows: client.jsonl `dd584952bcfd8a2db9d127d9828c37e7e04b77947aad59be8477f8960022532d`, candidate-started.json `1d74ddd1eb3d4d24a8e733908acef1acd1d387d1650e0911ae87b25b4daba9b0`, worker0-executions.jsonl `da1857fd5a16f2a218ce22e21fac5ecb65dfccb8278c84dd7d402925cdf0adc6`.
- Debian: client.jsonl `6d4c1b0e1060d784b4070459fcbfcf69fd3b13703742edfd27bdb934da9b627a`, candidate-started.json `dc59a2be1cb7a6fe689ddece8046985347db405c8f6f1cb65825b227928b6d5b`, worker0-executions.jsonl `e9192a4bc8dafd84786ff9d9c97901d34d15e67b7208dd3910f0084872a83bbb`.

### Batch 212: Reject missing startup paths while preserving an unrelated domain

A02.01 missing executable and working directory with a valid attach control, frozen ab9780cb, native Windows and Debian PASS. The missing executable reports spawn_failed; the missing directory reports invalid_spec naming working_dir. Neither enters the SDK fixture or registers its handler. The healthy worker keeps its live native PID, registered instance, and two matching durable execution records. The same corrected specification starts and registers with a separate PID corroborated by its entry marker. Sequential dynamic attach only, not static bootstrap or whole-family qualification.

Windows `2ae9c73bec42a74e6e9ff7c0c7bf7c29d5d15d51`, Debian `85a6482753fd1e0a9f7b681af6b20610183612cc`, shared tested tree `771738f76f44288bb391f7e8851370b832dcbab8`. Nine source hashes and retained records independently verified. Supplementary SHA-256 fingerprints:

- Windows: client.jsonl `e7d5603f05f042f0a201292dad00b7d00e78857f0a3aa470acb29bcfbfe862ef`, startup-entry.json `e36e93431313194b78c79b60cd49a5d46092687ec4cc9c979de6f57084668b99`, worker0-executions.jsonl `85dc80ee5af259b65b8ede79db31a415e51d473dec6f711135e67a6163c59c5c`.
- Debian: client.jsonl `ef8599c1781d2b09c0ecfb82911e3d81b3e99a2f003dc111f54ed340921198b9`, startup-entry.json `04d4342e41bdea0f57f2ef3a6dd25629122fb918338c3b5bfca3192e674d62fc`, worker0-executions.jsonl `f8665c52f19da88fc3dc13fa05c14e917ff2e0c089c40330da7515d6872bdff5`.

### Batch 213: Declared domain identifier rejected before dynamic attach

A02.04 invalid_domain with valid_names control, frozen ab9780cb, native Windows and Debian PASS. The attach reply names domain_id and the invalid identifier; no candidate entry or registration is observed. The healthy worker retains the independently observed PID and handler instance and completes a real call with a matching SQLite audit entry. Correcting only domain_id makes the same fixture start and register its valid route. No invalid handler-name case, static boot case, or whole-family conclusion.

Windows `8710ed2a7ccd13ec0bb52c2d2b24028dbbed214c`, Debian `84eef149ce347f6216818e6b79789795c3de0653`, shared tested tree `72cab7db6423214ece4eb2b9073c4bbe7dcdb2d4`. Nine source hashes plus frozen artifacts and raw records verified independently. Supplementary SHA-256 fingerprints:

- Windows: client.jsonl `12fbd42a88d14561280f4a794a0a8f78b09a330dbc4e4ce3cff2f89a0787621f`, startup-entry.json `a10cdf4e00c0ae9008ce93566fd298dc003e73e9d30dff390270205e01705644`, worker0-executions.jsonl `33a82c15bb3df4174e111f403a9710791364d521ceab1fe6080ea89b4b25cf79`.
- Debian: client.jsonl `d0299eaef556e507c7fdfffc1d1d9aa617107b9c07346f5db7b6d3082f33632c`, startup-entry.json `f4e184009cc2314f79f7c20d8360e0865b416085176b1cf65cb67b956fad4004`, worker0-executions.jsonl `02d3b576bf72c448205b0670debd815ace0ae473a1b355d31b1657bff967b58a`.

### Batch 214: Native process and endpoint snapshots around rejected dynamic attaches

A02.05 rejected_attach before/after, frozen ab9780cb, native Windows and Debian PASS. Duplicate managed port name, zero port and invalid address are refused. The healthy domain retains its independently observed native PID, handler generation, SDK health route and two byte-verified TCP endpoints. The candidate has no route, and its intended TCP addresses can still be bound and listened on independently at each checkpoint. A corrected configuration then starts a different native PID and serves those same addresses. The test covers only the declared addresses in sequential dynamic attach; it is not a global orphan scan, static startup refusal, or whole-family acceptance.

Windows `28b0beb5db89083ed259e4a7e9b77d9761de6c62`, Debian `38fe45622e942f7c4fe3fbcb6a179f8c1ec64901`, shared tested tree `c8961b40c4c977b3dd740356f85bf8a61875f2d3`. Eight source hashes plus artifacts and raw records verified on both systems. Supplementary SHA-256 fingerprints:

- Windows: client.jsonl `8d283e6611cd971cdef6deeb706730dd660ca2c05aee6643921963e6c73c9fd1`, attach-endpoint-observations.json `2fa241e41adb50f345e207e25a430c078aa64beafe8eb766b95359f9e064b2f6`, serviceb.json `786c81058a55939f52a25000a88e2f98c92a4f66ee9ded2a6c2b7445913ad64d`.
- Debian: client.jsonl `807091b186a9c69cc5818fe45837ea5d2172e8fe33f023096bb5d8bdec7faefd`, attach-endpoint-observations.json `0383ffdac06a26761033e4297f34fd9aff0305a866cd87beeade3064d68fbd78`, serviceb.json `a0fd0a5e091efeab76aefb22a95520c0ed5b4a0984e66c3a5077bc2ce8866354`.

### Batch 215: Static boot refusal with a separate healthy instance

A02.05 rejected_config before/after, frozen ab9780cb, native Windows and Debian PASS. The ordinary startup command refuses a boot config with duplicate managed binding names, gives the exact configuration diagnostic, and leaves its isolated DB, project root and fixture process entry marker absent. On the separate healthy host the old PID, handler route generation, SDK health and byte-exact TCP round trips remain valid. These intended candidate endpoints can still be bound independently before and after; corrected bindings then work by dynamic attach to the healthy host. One static configuration variant, not a static positive boot, exhaustive configuration suite or global orphan scan.

Windows `97f6d028f1377f8077a2d242e7b67d175557b3de`, Debian `34077ae288f51eca7ba1a7a9c2f5c870c870fcee`, shared tested tree `63b4bc1b016d302c814030a5ef0df9e5c2f2ce81`. Eight source hashes plus native artifacts and raw records verified on both platforms. Supplemental SHA-256 fingerprints:

- Windows: client.jsonl `5dfccfb2e0b39441b6466354c072a80d2e99c5b0915af3fb481a1c1621bd29b7`, static-endpoint-observations.json `f721a9b5227d76c8807f25c8aef29bd3a59b5af83aa07a8e5bf60a2650e055af`, static-invalid-boot.json `75bc8ab3d19bcc40ce8231bbcf3d9cfe802a17e9d99e25a8ce68de668d99783c`, serviceb.json `fac6b9956182dbd8f8ffb8e04bdffbd26443d5c1cab22c102e42a2f7ea6081f2`.
- Debian: client.jsonl `077ebdf6f6abcd937b1a590f5293d36ee01e90317e32dce7edcb75995da0b2d4`, static-endpoint-observations.json `07b5165af53085711a774eb41c1e5bce40abb7120c4adc265373e38f2e61b0e5`, static-invalid-boot.json `223dd0dec16895311bd2951f97a174bdcafb01c43bef7b36a4e53f4ad7ef366b`, serviceb.json `d97eb6feed9c2ca4ec18614ce32524184aaecf5133f3b7a3417b9c36a104fb4c`.

### Batch 216: First C4 object under the root carried forward from zero-domain control boot

Frozen ab9780cb; native Windows and Debian PASS for this supplemental sample. A healthy isolated control boot had no domains or routes and no physical configured C4 directory at ping. After ordinary dynamic attach and before the first object write, the configured directory existed but the object index was still empty. The fixture's owner-local SDK write then produced the expected object under the configured root; a fresh SDK read returned the exact bytes, and independent read-only SQLite and OS file checks agreed with the owner, virtual path, and bytes. This verifies later use of the configured root, not eager creation at zero-domain ping as required by the current A01.02 matrix, and does not credit that oracle or the zero-domain file-config entry. No entire-family acceptance.

Windows `e09891331d9ac2f7c8f1867bf6660cbceda27b3f`, Debian `78ac9ad7a94782952e3f0526e469fb87b198604b`, shared tested tree `bf170956d39d38294baffc5980f3b8209a713dbe`. Seven tracked source digests plus native binary and SDK wheel read back. Raw SHA-256 fingerprints:
- Windows: manifest.json `8e43578f03c95d38367c0a1b5ffcf60a050e17fd7f40e9191c573fb23a3f0279`, results.jsonl `03a4a24065ce3d4117856c9a1048679f939dfb92b28557e99ea262ee8dfe998b`, client.jsonl `7bc4923f0db8c50a755c9eb7da008ef44469659d4332d7b3422999761a9838fa`, c4-root-observations.json `695eefe4f876793ad1906366362af1758df13db37a03da7fffda1728a42530bb`.
- Debian: manifest.json `00b6db8a6670dc2c8172062c20265e11fecb812d58ff823082af8fb35ca841d8`, results.jsonl `34f87a45e266dd9b687fe83985cee0264e76a1acd6063f74659eb4535ec09303`, client.jsonl `d5e768a5aa180e6f36fb3f19a7bc871964a97470ce174a04e85cacc8cf18dbb0`, c4-root-observations.json `e24c0c2df2f428bd50c9605a56a4585f412fbf12763f61b77f1cc1754cf8a86d`.

### Batch 217: Public Python SDK handler name admission

A02.04 invalid_handler with valid_names control, frozen ab9780cb, native Windows and Debian PASS. Ordinary public Python SDK registration in a dynamically started domain on both native platforms. The process start succeeds; the handler declaration is refused with contract_invalid / invalid_handler_name at handlers/0/name, the candidate publishes no route, and the original worker keeps its PID, handler instance and durable outcomes. Correcting only the handler name registers a callable route after detach/reattach. No Node/Rust SDK, static boot, concurrency or whole-family conclusion.

Windows `2e4864b0af350d4a0d504733c1f379190ed2333f`, Debian `07e804b48f230a288d312bac738f77c69aded4e9`, shared tested tree `4e5d2bb73a21a4aa1db72da9fff4bc5988616450`. Nine tracked test-source files and platform-specific artifacts verified; the loaded SDK entrypoint matches the frozen source when line endings are normalized. Raw fingerprints:
- Windows: client.jsonl `17c1917ab856148f02d711d64bf235b56473e9b04b4c42813c389b90d37d431e`, sdk-registration-error.json `ac80160d8e1131ce7e518db3068d68518d4a7b3ee329fb9eafdd0d5cce516cde`, worker0-executions.jsonl `d68549876dd52290ee0725f0a3992a3b64d39429ecb782aa5f35722d3d5e8d85`.
- Debian: client.jsonl `28c8f9683a9f2de8c1273a86b6463886d0a54f0ae5febce7c7274f58fd70981b`, sdk-registration-error.json `c544f19d977d5571c091d90c6ce1513b68115ac5d2df135949f40ae9f1c2bba6`, worker0-executions.jsonl `639de64d8838a0374ce5de4816e269ae0419f9c24e1f1dfea06745aab6820028`.

### Batch 218: Required nullable property via public Python SDK

B05.02, native Windows and Debian PASS on frozen ab9780cb. Same public Python SDK handler and message type. Explicit null and a string reach the handler unchanged and have matching durable results. An omitted required property receives contract_invalid at /required and never enters the handler. No top-level data presence, Node/Rust, or whole-family claim.

Windows `6f0d683c2a864259e24affedf35f89ae08d4cd7a`, Debian `0d22a0101421d802bc77d87a3d0b0ff6fc127920`, shared tested tree `6271ec153649578a9e1c54917d69af3bf5773ffc`. Seven test-source hashes and frozen native artifacts were independently checked. Raw SHA-256 (nested receipts, handler trace):
- Windows: `150c8303cfa65d04bd58f79167da52baa3ea7a8a578d0fd58c511117fd75c5f3`, `fa7beb3202c92d8d8fe3a3b2dc5cef12c3a04c91212704001ed47061956fe3d3`.
- Debian: `cc1b92ffc9f355103f47395a71c12abfdc4f612a0c42907a39010fd357202851`, `882fa419de378496e9d79259dd46e2eea618d7c9d4b2cbb3e9a90b717a891c79`.

### Batch 219: Native source process exits while the delivered target is gated

D02.02, native Windows and Debian PASS on frozen ab9780cb. Strengthens existing Batch 57 witness rather than adding a new atomic variant. The source native process exited before release; the same target process, route and Started state persisted. After the gate opened, one matching effect and one durable Completed audit remained, with no live delivery. No claim for kernel exit before Sent (D02.01), raw transport cutpoints, or family qualification.

Windows `6713168374b67beecfcd999c7e2fda87ed1f347c`, Debian `22ac3f9ede36925655e81dead9e75618b8c0c9fa`, shared tested tree `50054b0d0ad9d1147393f6bda9050628c053d59b`. Independent audit checked eight tracked sources, platform artifacts, CLI route and PID evidence, handler trace and raw SQLite outcome. Raw SHA-256 (source/target observation, target entry and effect traces):
- Windows: `ee08a99087970aa894791022a08fae33dba85a7156991b4bb22a3bb25433934c`, `ed920d8c372915b086031460d69e63d1d0cbace2e24a1ba423d727404d0930b5` for each trace.
- Debian: `bb1196761b1bf39a562d2579f66492fdef91347d781bf311e4c498535a651554`, `08164c0f77e2d24d88d0ecb30d72544d778a703c94ebc60ceade897a69c27a82` for each trace.

### Batch 220: Confirmed SQLite state after native process exit (M09 control)

Frozen ab9780cb; native Windows and Debian PASS for an isolated process-exit control. Confirmed C1 content and its original durable receipt remain identical after forced kernel process exit and reopening the same database file. The SDK reads the old record, accepts a fresh write, and the trace shows no old replay. SQLite reports WAL on both platforms; this does not establish the OS cache, filesystem flush or storage durability under power loss. Debian used SIGKILL and Windows used TerminateProcess. No VM power event, C4 durability or whole-family qualification; no formal M09 atom is claimed from this control.

Shared tested tree `24a326eb8add06d597adb3d3cafe64dd2eda25e8`. Eight test sources, pinned binary and wheel, raw before/after rows, process termination and handler trace independently checked.
- Windows `466f299eb79b898a36420e35e73ce2033c771e32`: manifest `e1bf4e39e165f6e44b8f7b52da5158d5ef4bb1c59f78a5a889e40a429666937a`, results `fea65d84e009c7baae9b40780a3695ce7274a9c78dd3287179789b26d39ec20c`; sqlite-before-exit.json `d92cbe28f104c68a066e98a8d767f78a8edc0debd12f9d71aad3f2a00dccfb39`, sqlite-after-exit.json `3c221197465db3ab405b6a8d28b74935b6d354efebd48be78732063a02f8f2ae`, worker0-executions.jsonl `cb37a6550b832f464bd2f280f2e2933c811f7891a8d5b7c29a71fb9c7f0cfcc7`, windows-terminal-abort.json `b6918743d0dfc932a106214de4deee4094aa0adbc4ba53f12c666adfbccb04df`.
- Debian `20149a0605a5b523dc8f0fd17a163f3552edca18`: manifest `669d92bf33125725eb34ab86483c380835fbfb518c9abb9b5ae63440854738bd`, results `46d91a14b359c90edfcfe2c3f1e356d408e4e90817ccab202afec9992d60cda3`; sqlite-before-exit.json `61e0deb3224c165380a39bccfe623bc5f207966b239cc9fc7d2b5663322813ce`, sqlite-after-exit.json `5753e1f5b418376f0d40d48af7307c0eef37adeb52b78f6eb295a424d832d9ec`, worker0-executions.jsonl `78559ef7ba52408e5c1f9c399454460869024796db7834183dc3dc020c0347bc`, faults.jsonl `3e4d19ad2013b36c9cc1628150a02193c45d0d95642538f23cf2626d46888cdd`.

### Batch 221: Ordinary detach and immediate same-name reuse (J08 normal control)

Frozen ab9780cb; native Windows and Debian PASS for the normal control. At the first check after successful detach the original native process was not running (its procfs entry was absent on Debian). An immediate same-name attach registered a different PID and handler generation, while an unrelated worker kept its PID, handler generation and successful calls. The four completed calls match the independent handler trace and durable audit. This does not observe internal wait/join delays or interrupted/error paths, and is not a full J08 atom or family verdict.

Shared tested tree `46129193f9a8eccce5adaac7a3533c75ee1481b6`. Seven test-source digests, pinned native artifacts, CLI sequence and SQLite receipts independently checked.
- Windows `e3880d3d88c7aa88d42190707360ba8d274285bc`: manifest `a7279f5a2384c254722114dec9180a0e97daf2c45c0381a96ea5282a824a4575`, results `ea50acd3111affb7f3c5fdf6dc5a07ab7527a490b4c2fea8631e4685b53d126a`; client.jsonl `b9b276a2c6de531e44597ab3e77f550fe9af0ee8e6044d33329e797fe4e39b53`, normal-reap.json `20c4789972f3c2c9139475240b14ceca544974f565528734f4f57a53468b0bdd`, worker0-executions.jsonl `d09d8c596e4230c3fc2494a53cde7ecec2b5f691de1b451fc639eb7a34f598e6`, worker1-executions.jsonl `7a833e853f15fbd9374b85b2d671e704ad6e64891d13686f8fb8e5a7d92c01db`.
- Debian `8c6add025e8b3974fba51bc9f5bf1ade832ad4d3`: manifest `6cab5625477157eceaed5b0ccf89260d98a1cbea7b599c2a4846fc5d349d7c21`, results `061d4db5db4736f89ffffdfb50de0121b804a937ccb6102a0d2a7ce6671b9814`; client.jsonl `17cec0c5c1b8809c4187827c9c3a3c2272299e1bd571fe9ae3238e07422b9bb3`, normal-reap.json `d8861c888ff337ebe0353e8893982579c5aaf5f4c3c3fc4713131042deb1e9c0`, worker0-executions.jsonl `c748f905118ed644c3776d6f43859ba4b00bf39ce6cebe045e719abad47683a6`, worker1-executions.jsonl `4127807e77c761bece89d4d73967f7cdd7315e0160a7a6a50b68f6bbd121b277`.

### Batch 222: Offline CLI and control-pipe built-in discovery

B09.01 cli_offline and control_pipe, frozen ab9780cb, native Windows and Debian PASS. Native public offline CLI and authenticated control pipe only. Offline kernel.storage directory and full output are identical with the runtime running or stopped and no ATELIER_ environment or pipe argument; they agree with the live built-in projection. The offline catalog excludes a genuine live business route. Discovery executes no example; one separately issued business call does. No raw protocol, Python SDK discovery, all built-ins, or whole-family claim. The first Windows trial incorrectly required normal exit from fixture cleanup; the corrected test verifies only that the owned host process has exited, not its exit semantics.

Shared tested tree `95e12d8ff820912cac85462975f2359332e48a17`. Seven test sources, frozen native artifacts, offline and live projections, and durable control independently verified.
- Windows `f803d844a00bb71a58dcebe0b733bdc8a9f74167`: client.jsonl `6136f1d5e802a4cf4145cc4b02321657652d6a458fc5c14207912ae9be07aae2`, offline-discovery.json `563f22aa68e99662d567f2d38ae79d1bd1c5a7be46c23a9bcb061dceee5950d6`, entered.jsonl `33f65c490681935aef6118c032015bfce716484f748296709e0fc076479119dc`.
- Debian `72f3b94e4d1cb123b21685e93c43ba203f5ca931`: client.jsonl `b7dd8eee33faaafb043f37b35fe35feb49ac970645a332820575a3ed5d24c102`, offline-discovery.json `3f48bbf052e414fd5e8e8f715203fa8383db2a39f0df0d68b9ffc02f01880173`, entered.jsonl `bef94dd5ef9409d5674d2a43bc766a12e12668fcf7e0319bbca5169ec7e85f31`.

### Batch 223: Public Python SDK handler discovery entrypoint

Public Python SDK entry against a genuinely registered active business handler. Exact directory/full field shapes differ as documented; same route and live generation, full contracts with all three message types, no example execution, independent positive-call durable receipt. No raw protocol or whole-family verdict. Native Windows and Debian PASS against frozen ab9780cb. Earlier fixture assertions incorrectly omitted documented active business metadata and the contract name; corrected on both platforms. Reuses the existing module, does not add a case to the inventory.

Shared tested tree `4a7b716863aadc2dc8894810ae0d7fd80f9d9296`. Eight tracked sources, both frozen artifacts, the SDK response, handler trace and SQLite receipt independently cross-checked.
- Windows `c3fb663c1409eae17ba2a3e6b08a240eca761ac1`: manifest `a812d6e1aa091867978d78c165678071a0b7589fd4305723da9ad430ecd3276f`, results `d8a2091e08330d6005795a92e5966d7a80b50ebd8db70762639a401f3a261fef`; client.jsonl `ca8ff78d4d2eccfa1628c81c6b9110fcef28160a0f8ba1b33afba8aca06068c9`, sdk-discovery.json `31a69139784834957d6c1138b3c6cfef9cf995671d82862a7a273a0cfd875fa9`, entered.jsonl `0c4a33e7a42f91561148f53ab23764ae568787d4fb2420b53b1a3b41a65c9284`.
- Debian `0ffef5bf7be6e237d6867dcf0934ee0b0f1e2c15`: manifest `a22a4d67cfcc5fa22c8802ffe68194164971f104bdd514ad0baa85faf577b7d1`, results `c660bbc78dc5800857d928fe298d207e7632f07a3f4a1a290f92b0a1c30523b5`; client.jsonl `571a1917e258ce9d7e0aa66c5e87801179f639b02d14879818321a486baafad7`, sdk-discovery.json `9de396eb8ee91dd17a7dd77d04a6bb25d255f4fd6f741fc0e7135a21b079eb7b`, entered.jsonl `99da955b276a1f62c8b4e16f3f04e6cc882d8dd0d97d74c0b932ea953e1a3a69`.

### Batch 224: Invalid success structure and committed effect (B06.03/B06.04)

Structurally invalid but JSON-serializable Python SDK return. Target, type and failing result field match the durable rejection; matched valid control completes. The fsync'ed fixture effect precedes invalid return and occurs exactly once with one durable rejected outcome, no live rows or observed replay during the case. No non-JSON SDK encoder failure, restart/recovery, other SDKs or whole-family claim. Native Windows and Debian PASS against frozen ab9780cb. This extends the existing module without changing its count.

Shared tested tree `a71d931c92349a7ecf5d4ef5f434baf0df1b8893`. Seven tracked sources, both pinned artifacts, CLI, raw SQLite and fixture logs independently checked.
- Windows `eaf0bf1a707066be6cc48cc760cdc98996c25cb5`: manifest `2f629aae2ca6c61f840fd9c368e131a0256deb8f0c757ad53f51812447056a44`, results `4e56e9de8e4ebf8282a2a1b24f7fffba846316445f1d9edbace93154253c15b2`; client.jsonl `f31efd0fda888e86c1c938ed9fd2694688438d37363735eea9bb666f7f3a6223`, response-contract-checks.json `181f0e92e8d17626a2e0d31257a36050bfb346c35ea1bdfc3ed924cfd633499e`, entered.jsonl `de7fe59fd94f28fdabdd67f13d9bc1d29fa08781c15bf6561a024f132504da7f`, effect.jsonl `27e07ea18cb6e1035657b95c453c05647cdb7d7280a17299b6ee3c1dae3b2590`.
- Debian `1860e315aa119ff7b66b994b7470d4ebe356700e`: manifest `6da50498e89f2c8a863490fbf671df3e6dc3c902e67f69b7c3f5ed6e8379b61e`, results `fd634dbfaad8ca7fd2dccf468314f31488a31eee46ea6de7ec42ae8604d39452`; client.jsonl `472bd47ca2e6f98a233dbab59ac50f2ae0e2557dda7b483f2d2c67476d7b5c25`, response-contract-checks.json `3cabd300134a0cdd04a0bb069ee5b757eb8a53f791daea75b51663e0510e1896`, entered.jsonl `4faedab036ecf247f2d281175354160298e7cb523611af4265bac43566aeb32e`, effect.jsonl `f8dc081e60092800ad900c8c96c62ccf5c013f19ba46cecac694749fafcd3542`.

### Batch 225: Explicit request rejection and zero handler entry (B05.01/B05.04)

Ordinary Python SDK requests only. Seven independent rejected requests, including non-object params, and four valid controls. Each rejection has a unique durable receipt and no handler entry; each control enters exactly once with original typed data. No malformed transport, other SDKs or whole-family claim. Native Windows and Debian PASS against frozen ab9780cb. The first trial expected a schema error for a non-object parameter; the observed rejection belongs to the input-shape check. Corrected that assertion and reran both platforms. Uses the existing module.

Shared tested tree `0ab6e594e0010324fdf5895ee06814eb3d1e3f54`. Seven tracked test sources, frozen artifacts, submitted public SDK arguments, per-ID SQLite outcomes and independent entry log cross-checked.
- Windows `5e06fffed552a3f5b9bfe9159b5e8b61669e9d94`: manifest `2758d96c351f6cf980330992072b85a227d3d5ba2dd0ca0aae4d0bac739aa56c`, results `43710d22ffba4da4bc7599ab06fe13c33d9cbe970ff8761eff5cc6de5ef62f9f`; client.jsonl `66bd4648d7b929331ed92c45d6e8afb7834da8f9c710c024c933f77efc7372f5`, input-contract-checks.json `1ae9b5bbdc13298df478f11ef8d008afbf7df8bd534826683428c31fa38aa811`, entered.jsonl `458666fabab4efa779874cdaf3e4223b488c1943cd8d44391881dfe0fd24a00e`.
- Debian `75082bb9f08e1052078789486f5ac79b21702ded`: manifest `82d2d561be9d1af7df379bfd9ed31ca0129e71cd58eb65ed06a744790d1177df`, results `5d17c8a6500c03aaf3513b003c299b15d149ee3fa56440f014a6162f49002b07`; client.jsonl `dccca8c5d3d5d4c080567d1683722879e4281ad881710d38c6cd8fc8021c6085`, input-contract-checks.json `bccaf308c92f0101ab509956a11671570486f6546c93e24dbd2274ad16f15986`, entered.jsonl `6a74d04e1e596d2e43bf039dc556ad6d1101a99bfc05c2530fa22759667ba261`.

### Batch 226: Query and registry evidence across index maintenance (F05.01/F05.02)

Native Windows and Debian PASS with frozen `ab9780cb`. Both hosts observed six phases and 18 public Python SDK queries. SQLite independently shows the newly seen params field registered before its index exists; the params-only row is already returned. Building both indexes, dropping the data index alone and rebuilding it preserve expected matches; the unrelated and no-match controls remain distinct. This does not cover interrupted maintenance, all indexes removed after building on this fixture, the query planner, or whole-family qualification.

Shared tested tree `464c4f5b62e5af01ad44ad2861224114efc87b8f`. Six tracked inputs, frozen artifacts, per-phase SQLite observations, and the 18 SDK receipts cross-checked against the durable outer CLI ledger.
- Windows `500ec540d5da5f0bf56505dadc0629bbfc6f9084`: manifest `ed1c3c88b669ef4cb151e9f779fb4678f22eb723c1350bed8dbc04d0e3a0986d`, results `67b5086de67bfde004c97e142dfa0924f9004e616b0b5254317baf97d4c781fd`; client.jsonl `70292ab81f32d81af5268bf7e248891ef9c2e5481fa74710d392027796c511b7`, index-maintenance-phases.json `44264f71f18f91b12f1dd21d9946ad87fc59ecd8ef6eadff5f85d620964e91a0`.
- Debian `f0bc870b1adfb6c5c26a4c2af6c88b171a3bed02`: manifest `7ec210376a9cc9ad15b51e3207bffe8176950619d08b95e3197d68fc750c97ac`, results `0d733b670b09d22b2e9e59698b288581ca4488ad8b6f1912e8ab7803dcacd097`; client.jsonl `ca7f39eb86ed62f13e6c2f0ca6bc4014792fa84f804e1238656de0214df5c0cf`, index-maintenance-phases.json `857212591fb9616e4770179c208ed7c51456d18e59a83c9028244569930a3cac`.

### Batch 227: Incompatible response contracts during rolling cutover (B08.03)

Native Windows and Debian PASS with frozen `ab9780cb`. The old request reaches durable Started before the update and stays held; a new-generation request then completes under the new schema. When released, the old request completes once with its original ID and old-schema payload. The new-schema request before readiness and old-schema request after cutover are rejected with no extra handler effects. This reuses the existing module and does not establish recovery/replay behavior across restart, other SDKs, or whole-family qualification.

Shared tested tree `195606c3a0c7d84dd8ef01e4df1dafe82c571099`. Eight tracked sources, pinned artifacts, separate caller response, generation-tagged effects and per-ID SQLite outcomes independently checked.
- Windows `f6f32de95e4b3103ae54ae70243c369bc5ff9625`: manifest `d04dca7a85271978e8a5f8065ca44f9b080adcb8e3d86a3900f91dd7b7cadb7d`, results `b6078f105ed8b3bb4efbd756dd39516abe1a3d1fe67dd4641e767b8601bbbfe9`; client.jsonl `a04ff8618c185a24f98acf553dcdd85517dcdce8140dfa669a6e5369ce2db8a0`, held-caller.json `a5dec456865f4a6eb9e7b91b19ea7b4e300bdb0329e6c238d107ed929e6b8bd9`, old-entered.jsonl `b8a98a857fa053a3e3d69201b37e1022a04fdf7d6dbd7d25d46d8e169d6745ec`, old-effect.jsonl `bd1100b8909843fb4a3364a35b8c98ca59ece3bb46ccc763aa0178ead9def0de`, new-entered.jsonl `cb4262f95a4adbc80ad2fe21ee903ebfc6c529ecf3125653cb84ca053260f53d`, new-effect.jsonl `cb4262f95a4adbc80ad2fe21ee903ebfc6c529ecf3125653cb84ca053260f53d`.
- Debian `596135680d023810c5d7eeee9097fbae6d1e326c`: manifest `81e24b12fe4e20f4712277138409f4200808c5b5c52fdaf7a38351db234cb2db`, results `a599c133e87b2442a6beb6a64bc0780ae78cd037c849ba3acebd4e044d2a8328`; client.jsonl `02918601b5c548e69b9c8752234be4883945c0773f4f9de105096a0b824a8155`, held-caller.json `a8c179510080139b4e51ad01a9c9ec121217403df8077adc1a9a882ffba4b05c`, old-entered.jsonl `a5f5242a4f0600866995023335516ab5a5953307a3c0389d1e8cca302517755f`, old-effect.jsonl `60307bf7251eba6a7dde0fae87e829c525f3d5a5a8d4ff413b01958c6e5d4d2d`, new-entered.jsonl `8b12f5828a82b13ba1cd59294b9bfce93bbf8fd382d37af50a01faeb62cf9ff8`, new-effect.jsonl `8b12f5828a82b13ba1cd59294b9bfce93bbf8fd382d37af50a01faeb62cf9ff8`.

### Batch 228: Pending page order quota and slot reuse (F12.01)

Native Windows and Debian PASS on frozen ab9780cb. The physical pending registry reaches 63 then 64 requests and stays unchanged at capacity; an overflow field remains queryable once written. Offline maintenance promotes one queued field, frees its slot, and the restarted domain uses that slot for a new request. Seven tracked sources, pinned artifacts, raw registry samples, SDK traces and outer CLI audit rows independently checked. No online maintenance, structured diagnostic, or whole-family claim.

Shared tested tree `92d6813e03eb934b81787cd11ac82b4a65884612`.
- Windows `528d6e14837cdb932ffa54c7ee81af3fdb439713`: manifest `909d1f89c90721988feaba23b79452b9f50eca0d6e54ee8b19452502e2ce32d2`, results `b6c8a02945e73c37057cd2c907057f86005daf8064eb52c9597816e4eff9479c`; client.jsonl `000ac8f8823f0ddd5eaa3de6f69303a04d68832ade975d4d0a728a12e649303b`, queueorders-receipts.jsonl `bfd3145cfd700cb25cfccf9d24dd5cb1a1aed872cc3c536ee1076a6bbc372014`, pending-order-registry.jsonl `5b323d5021473afe72eb0a2eca9bcc8961c8b93a2a4714749c2aa5e2db762bd0`.
- Debian `da576750b1081fd2e01661455d3f23b53367ad0a`: manifest `6c6aa9bf8cd688c78aff2b8b5ee760e78dd0dfb7c41d5b125492714c325b783d`, results `4d44f0019c2f6985c0bd6f76acc0d023e8c4dd118093aa03870bd09a7696fcf5`; client.jsonl `5ef03a47b7b3e049abde8a71b9809236faac5288bef48b79b05098ffc6b22664`, queueorders-receipts.jsonl `a6171e295438aebac6afea2365fc0135f2b0ce28a2c384898b4fac2404992c8c`, pending-order-registry.jsonl `ff61098962f225c5197edadf49275d7ddb3cab5bad5ff84ac68504578d01bc70`.

### Batch 229: Live keyset continuation across committed writes (F10.01/F10.04)

Native Windows and Debian PASS on frozen ab9780cb. In the combined mutation batch, inserts straddle the cursor, an unseen row is deleted, rows enter and leave the filter, an already returned row moves forward, and another unseen row moves behind. Continuations use the live ordered keys strictly after the actual cursor boundary. The old row moving forward reappears and the unseen row moving behind is omitted until a fresh read. Per-page model rebuilt independently from 18 actual operation/receipt pairs; final SQLite rows and durable outer call audit agree. Not a simultaneous writer or per-mutation isolated run, and no whole-family claim.

Shared tested tree `a146f0d4f8200ea6fc84b47b2f4afeefa80f4602`.
- Windows `6c357b5ed418cf5ded85794a5583791168c99025`: manifest `b8ea03187d3fce07a7b23a92734370f1b1e79dae8ea1ac40a75b9dd22f521ac9`, results `3cfff9d98dee1556b87821156ef7e7a0b6eddcbbe90a876db0ff5abcc1ce8311`; client.jsonl `82afd38b91b0472bdf7d880e4e8fb9eb469f594be54496aa29fea7520294cc1a`, pagelive-receipts.jsonl `ac879a9c0cb6e548da3610bc868e24e0f4d35005d1eedd0decf88b03ce222e1e`.
- Debian `b378bccdf6768277ef08e313b5870b475beecc0f`: manifest `e1a5e2a06e105ddd37fc73a78bc94ee2010c4a928cbd1896da5e1b851c754ebf`, results `de9d266ea382eeb0477a11aa7f1ce1ab1e84676e6e546118249111451f4ca511`; client.jsonl `9347f7c1c74ca2568bf02de1f4aa7c302f7436aab74d7056a24fbaf360d2aa9c`, pagelive-receipts.jsonl `619a2cde02278d1e1f578c6832b804ace92ad4649d73d57d2ced54b3bc7b9bdb`.

### Batch 230: Retained dynamic launch spec and explicit override (J06.01/J06.03 valid)

Native Windows and Debian PASS on frozen ab9780cb. After the attach input was edited, an update without a spec used the saved launch args. With that saved spec still pointing to the old fixture behavior, a valid explicit update selected the new fixture; a subsequent no-spec update retained it after the explicit file was moved. Independent review matched each of five calls across directory instance, CLI receipt, execution marker and durable SQLite audit, and matched the successive PID chain in control receipts. The missing-file call is only a local CLI refusal and did not change the active route; it does not establish Supervisor rejection of an invalid spec. No J06.02, concurrent update or whole-family claim.

Shared tested tree `c80d4cd85f2914fc383dfa1861fab8244c23f29f`.
- Windows `17037f2d2f550aadbcbbb0f60d286a05ec53a842`: manifest `d16a1fae1e4bdbe600780d67e8d1bd4e7dc6cc6e2c7aa57dcbd0c6aeaf33617f`, results `db4efb3b20fcac39f298c77c398a720fafc26118e308f29caa491c0d150f39c9`; client.jsonl `1a0db4b9ea4df97f0b2cc07f38bf3585f2cdcf68087cc5613b970c4acd691778`, worker0-executions.jsonl `a6424fe0d9f5da60706d8079639d20e5e7c83c1cf12cb39760be60e7fad9a8b6`.
- Debian `a1857914494f0c1c404120197320884fb37999c9`: manifest `d137682f4f1abde99528d6b29e9e4f377f69987da812440c540ed08635b199d5`, results `9351bfbaff608968bbe85b16cce8bc38b6ed4a009a3d250c047c699ef80fce80`; client.jsonl `5cf8270f6c5e4699f7bb1c5fdb59627163ef0d8b0ebbde2469789e84338543a1`, worker0-executions.jsonl `bea9fa5d84fba7218e0b2b785d312245abce78166684ff212fab9431f3341ef7`.

### Batch 231: Reload the authoritative assembly file (J05.01/J05.02)

Windows and Debian native PASS on frozen ab9780cb. Public Supervisor update without an explicit spec loaded the changed boot file and switched worker instance, PID and effective behavior. A missing file, invalid JSON, and a valid file omitting the worker all returned explicit rollback reasons, while the previous route, instance and result stayed intact. Restoring a valid spec advanced the instance again. Six real calls were cross-checked against the directory, execution marker and SQLite audit; the control reply PID chain agrees with the retained kernel lifecycle log. ENOENT is not a permissions variant; a syntactically valid but invalid per-domain spec was not exercised. No whole-family result.

Shared tested tree `8439870db0f728c5567856dd1ed75f006cec39dd`.
- Windows `f87fdd157c6d1db4a668b7915d5859bbed699f41`: manifest `3114adf97812763892b01fd9f9deac1dcfde11a6af8cc792da093839fc45607c`, results `54273b69d00e09c03acdaf1fbe845e2f5f710cb7a353c1fac7a09c016be90c39`; client.jsonl `6a43b6be32e44eabeb79724dd081d2c80dffbc634fc13a966719728c03a40dab`, worker0-executions.jsonl `379155101bd4c41f8d633be6a620d5c8b612b600a43bdc6652559f06a03add23`, kernel-config.log `4d934710f1733e526410017af01f85ee4504e8d11315b668efe01637107cba31`.
- Debian `3808fef9174c472b8d71b8c34e8204b38cc87f6f`: manifest `422625ce828c900498f8295f01bf320f160d5ff08bcd742d4ffd476188ba7f65`, results `95b943fe6c4c729809527c0b8ef03b7e6249458aa12b197eeab7f87bd83c0372`; client.jsonl `8e1b8f7996bf6318658a911143e3bd9910f665ac29478e104f37d1ab99fa864c`, worker0-executions.jsonl `c3378844ff8bbd55cf699a66e80adcc4406d76fbab23cbef65340215e17bfe1e`, kernel-config.log `68a46c67e6e1f0f8cc05f99fa1eab7d6eb97f939d42dd5ecaa05429c57dff694`.

### Batch 232: Nested Python file references with a shared virtual path (G08.01/G08.03/G08.04)

Windows and Debian native PASS on frozen ab9780cb. Both domains owned `shared.bin` with different bytes. An ordinary Python SDK file object nested in a request resolved automatically to the sender's object, while the receiver's own open selected its separate object. The receiver validated the initial 9,900,000-byte payload and two sender replacements via independently computed digests; its own digest stayed unchanged. Read-only SQLite cross-check matched the three durable inner receives and all 20 outer receipts. After sender deletion in the existing fixture, final index and actual bytes confirmed the receiver still owned its original object (SHA-256 `2adeed9106ccc2623b088275a734f97ac39a81cd4fc8bcfcb10c5a9a5caf051e`). Not an IPC byte measurement, other SDK pair, third-owner sample or whole-family result.

Shared tested tree `9160ec9a7d02ee1b28181b86a1407028d5f8cf5a`.
- Windows `8d76bcc9faaf46aff1f9f22ed9965a2bc8273850`: manifest `3b10c8756152765da83808c6a377823855e1e5f5d2ab8f70d18bb73ed8890cde`, results `7470a0a05f2f01889089954c1dc8aed3cb9b001859857ce6f0e0ce164e904ba2`, client.jsonl `d0d394e7e8176131ef9a4bf3fe8d034bb59b883a5a94be09bcb4cf6b8853b23d`.
- Debian `36ecf3c3fde5b8f62697310738897a86b9f8aea3`: manifest `0f8a6d9d624f14f33e12db9a4044e7013e5504173c74bc9ff12936d797a419fe`, results `975f6681fd6c256abf1e9866cb3edbfd7412c1643b62388227d88318d15eba49`, client.jsonl `ee60a2d2cb5580fec2e3c03ad320ebbffa55bdb7b28617adc99c1c474de55f24`.

## B233 — J03.03 committed rolling route projection

Native Windows x64 and Debian x64 each passed on the frozen candidate. Before updating, the retained and retiring routes exposed the old schema and served positive calls; the new route was absent. After the control update returned success, discovery showed a new instance with the retained and added routes under the new schema. The removed route returned `target_invalid` with `target_not_found_or_inactive`; legacy payloads sent to the retained and added routes returned `contract_invalid`. The two new-schema calls completed. All eight distinct CLI call receipts matched independent SQLite audit rows; only the four positive calls appeared in the fsynced execution log.

Windows tested commit `c11b901412b23918dc39f14fc7dd32cb54b82edb`; Debian tested commit `358a30e966a03741595bffd3211f4facb9bb66da`; shared tree `9b7f0ccbbb8575386cee2217547d16b04f9043ef`. Eight test sources and both frozen artifacts were independently verified on each run. Run fingerprints are in the witness file. CLI trace SHA-256: Windows `4017bab6f8475f8e38a9509ef804b20376a730c702102c7cda26de4dd6974fb9`, Debian `349e2ca1528eb26574c2668c25e7bb80fedbc9a718c71692d1cd0e703c389c5c`. Execution trace SHA-256: Windows `4be1b2a468266e4bd6afe2049d29f671ca86ff8ab0bde19a07dfc5070053da63`, Debian `2dbe2abb4075404f78b1295eecf9091c0033c4da3c3fbb10f1f9d54d7428bd2b`.

Scope: one committed sequential cutover, ordinary CLI to Python SDK; removed route tested with the old contract. Not a witness for in-flight work, failed candidates, concurrent callers, other SDKs or whole-family acceptance.

### Batch 234: Explicit attachment after zero-domain pipe boot (J06.02)

Native Windows and Debian PASS on frozen ab9780cb. Two distinct kernel processes used the same zero-domain pipe entry: first without an assembly file, then beside an unselected kernel_boot.json declaring another domain. Both started with empty live domains and routes; ordinary calls to both names returned target_invalid before explicit attachment. Each explicit attach made worker0 callable under its expected generation, and the unselected domain never appeared in the snapshots. All six CLI receipts matched SQLite, with exactly two matching fsynced SDK execution records. This test does not validate parsing the unselected file under --config or constitute whole-family acceptance.

Shared test tree 33484a964db83ca6193d5a443f14b9bfc5c9cb53; Windows test commit 64c693f8b3b33a2d43f931942d754266a92aee09, Debian ffbb0b51640bdbddfd56836f4eb86f9de8e3f9db. Run fingerprints are in the witness file. CLI trace SHA-256: Windows 424125cc2b02f51483c14c3632f25d842ddef63ba57f5c2bb007fa2d09281286, Debian fa31885fa7e37fb6fbe34b55795f750a7a29a9a4f071427b2fd041af89dda9de. Execution trace SHA-256: Windows 66b5cd19a93aa3200af3e796ed4f1039987c589115a87d1466e83cbfd987167f, Debian f51ce650731472f287ca64014c8ee05138d0c804a054bc94c15ad81fa97116ab.

### Batch 235: Same-name attach preserves the active generation and saved spec (J01.04)

Native Windows and Debian PASS on the frozen candidate. An otherwise valid duplicate attach returned already_attached without entering the candidate or changing the old operating-system PID, handler instance, or response. A separate successful update without an explicit spec created a new instance that still executed the original behavior, verifying the cached spec rather than inferring it from the old process. The rejected spec only started after explicit detach and reattach. Four CLI replies matched SQLite and the fsynced execution log on each platform. This is one sequential control-pipe sample, not concurrent admission or full-family acceptance.

Shared test tree 2304c56e0f64233a495902a7554366661b938591; Windows 154b001dfe132f4f6a5bc7f6b91ecd382418a466, Debian 1ab2eef5d08ceb0165d911e5f3a8dfab897b0950. The witness file records both runs. CLI trace SHA-256: Windows 91903b60ae329049c5586135c23bec5b7224d57400abef0045ee1f3b1b1cd8ad, Debian 2f02d270c1652d91b846268a528325e0634c5bcd6a71f28ab1bb9aa212abf39c. Execution trace SHA-256: Windows 5db0c0ca0344fff7c332c138ed6ca3e2191f2e1d35c2a676c5bed8efdcb49990, Debian a398654e035e8ca7e51d9bac8d57208a0a9cefd095f7c1c7e6fecf3692e7a765. Candidate marker SHA-256: Windows 9ebb32ca130116b1e3718c8e76c8beec80ba4a245615fd6d467206bccfe3e8ad, Debian 3057505a4573a088cb49d92b849e4ee87659c359ff3eadf3ad086772bb10c77b.

### Batch 236: Repeated requests and discovery while Ready is held (J03.01/J03.02)

Native Windows and Debian PASS on the frozen candidate. The matching Python SDK completes registration before on_start and emits managed Ready only after on_start returns. At the held on_start gate, three successive ordinary calls executed the old contract, the new-format request failed, and full SDK discovery continued to return the old active instance with or without include_inactive. The first successful new-format call after gate release was recorded exactly once by the new fixture. Discovery then exposed the new contract before the held old call finished. The gate record, independent SDK execution traces, and SQLite audit were cross-checked. One successful cutover scoped to worker.work; no failed candidate, other SDK, or whole-family claim.

Shared test tree 80292379e87c2b6afd3e497c126b2e6e9becfc59; Windows 59e5ae8354f9a361de5d2dab732a3c0f7a4dd27f, Debian 980e7954b9982e4e27215c8b6bb614769c4495a2. Both run fingerprints are in the witness file. CLI trace SHA-256: Windows 449b1bc508b6514e577f206a4b0886e2011c02767d0e92c7ff6af943aa65e558, Debian 058943ae0d86c423ec7c78a36ce7f679166e918ad8157b92cfd3381ce481b41c. Pre-Ready evidence: Windows 3d84e19879d7dbb46ca46604038391e7df2191aecf71aec8bd9ef935e333c5d9, Debian 6f342e2b5f612fdc61f1885105709d7ac97912e9be54e2a7618ca0eef057123c. New execution: Windows c7672fe58e8b36d8058c33503d81b4cbf0f029c4cc1a37f0aef401bdcecf660b, Debian d79572dae9d83cf3e7e4b1b2a25b9d93bbd68f89e791a05eb630d7250068f17c.

### Batch 237: Invalid boot working directory preserves the active generation (J05.02)

Native Windows and Debian PASS on the frozen candidate. The running file-assembled worker had already updated successfully. The valid-JSON boot file then specified a missing working directory under the isolated fixture. The SDK manager reported an explicit update rejection identifying working_dir; the active route and instance stayed unchanged and a real call returned the existing behavior. The next valid boot edit successfully switched generations. Seven business calls matched the independent SQLite audit and fsynced execution records on both platforms. The PID and generation chain matched the kernel cleanup diagnostics. This covers spec_invalid, not filesystem permissions, concurrent updates or whole-family acceptance.

Shared test tree 1a8ba62d87c44428c0d0da9352c96641fba745a6; Windows 4ff2ed36c2155e3f3469fa4f18222e78227a293e, Debian 41ddcdc313e0dfbff0e9cae186a3552fd3eb0a39. Run fingerprints are in the witness file. CLI trace SHA-256: Windows b27504491b9807d3ffcdaf0bc65449355db1c7a10c8b61dc5ecade1d40703f64, Debian 444afc299a2286077007379e945f65d70ad5a1b643f921e3fa5c6b2d2ddf5285. Execution trace SHA-256: Windows 7b3a832281f77646acf2c7c2766982e7514015b94cd94f83b3590fb57453a31f, Debian cc9c3ec2df034022fbdc0125f0e88d6bc597a171b597de57182040daeb4b104c. Kernel trace SHA-256: Windows 0a0f8dbd2f386a240a02baf9d5e4ee7f9ac224a2ddefa3ff6a1e11c2842db71c, Debian 9f4f7312f8bd9e72fa72c46ab47ea4e58fdbd8de82344d2ad0cf7d29a7cd1279.

## B238: J06.03 invalid explicit dynamic-update spec

On the frozen candidate, both native Windows x64 and Debian x64 passed `dynamic_update_spec_sources`. An explicit, readable JSON spec with a nonexistent `working_dir` returned `invalid_spec` from the supervisor and did not fall back to the healthy retained spec. The active route/instance and real SDK execution remained unchanged. The next deliberate no-spec update succeeded and used the last successful spec. A missing spec file is independently rejected by the CLI and is not this witness.

Each platform independently reconciled six real CLI business receipts, SDK execution traces, read-only SQLite audit entries, four generation/PID cleanup diagnostics and six test source fingerprints. Tested Windows `f849caf58701c8bee57b261a2e2ce544f8e308ef`, Debian `48ad6ae3081847dfc98fbda6b7ed42712f97a5fc`, common tree `d1a7a531d4ebf3158a7ed29a7e4307e9a40397c6`. Raw SHA-256 (CLI / SDK executions / kernel log):

- Windows: `43b2fbc7c0a12ffbf4ea0b384e94d9d50cbb1f8c474cedb1f446428222fd6a0d` / `c590f687b688fac9dbc24dcb4bd0cb6abfcb758163a9c05912e78974227833cd` / `032833c665e547cdc9ff1ad597f0c62564e5cba67b0e8a9cb78580ba8beba2eb`
- Debian: `16f62031405837fa1c7a3bcd8320763d9b80422c1335512f7f0dfbece9f8ac3e` / `349cb87fa2375fdb522502465a324b8c5e4f44d5fcab1c9292694327646416fe` / `30b8cc67e225d9ce58afcc7d0fc46342903ff652c881cbc9638ee8b00dcfcf4a`

Sequential single-domain sample only, not a J06 family or G2 pass.

## B239: J02 rolling update rejects a missing candidate executable

Native Windows x64 and Debian x64 passed `rolling_missing_executable` on the frozen candidate. The update reported `update_failed` with an explicit process-spawn diagnosis and OS error 2, not a readiness timeout. The prior route and instance remained active and handled a real request. Correcting just the executable then activated the replacement. The successful update named the prior PID; generation/PID cleanup diagnostics, three CLI receipts and six test sources were independently reconciled with SDK execution traces and SQLite audit rows on each platform.

Tested Windows `025a22d7c6132648f60ea7fc40c23dc3ec92f40a`, Debian `8bdb1dfa073b4d70714c07dc107e24c84af65d9e`, common tree `1ff6da51249b0c6af5708ccb50d464e72e53d323`. Raw SHA-256 (CLI / SDK execution / kernel log):

- Windows: `035ac0078781d3f429f186d5b863991262600b458e8c36d9d48b4df37c9d4ef5` / `21b1592c106d7b9d41148dc0c899e5a8201688f72d8a310d19d8a1f56dbef817` / `727fe6f93f59f9dd577effd379e01d9f4b8e0a3f55fe02eb13456eeb9d4ddc1e`
- Debian: `cd9dacba7643d6ac8dc06b0994b5c30ba25fffc0e1834cfb756ab48270364a24` / `a73327b6baa30a114df33fa869b011377fb94a58b63410dfe041f23c0b7ed59a` / `b8bb19c2c0adcfcff6094e12913d3ef1d89f701c9604fe34d35f5fdfabf591d1`

This is one spawn-failure variant, with pre- and post-rejection checks only. It does not cover the pending interval, observer advertising, independently bound endpoint cleanup or the full J02 family.

## B240: J02.01 reports the candidate SDK startup exception

Both native Windows x64 and Debian x64 passed `rolling_on_start_failure` on the frozen candidate. The update returned `update_failed` including the first `application_startup` diagnostic and the SDK exception text; it did not substitute a generic timeout. The same candidate PID and generation were identified in the diagnostic and exit-code-1 record. The old instance completed real work after rejection. Changing only the fixture mode then allowed the replacement to become active. Each platform independently reconciled three CLI receipts, SDK executions, SQLite audit rows, process diagnostics and six source fingerprints.

Tested Windows `8ad450efd015d552f55f66bf2ac5cbbaa1a11156`, Debian `89beaacf4c7eb8134e416a50c684cd87497375ec`, common tree `338a884026f65a2637605e0a5967dd58b55137b4`. Raw SHA-256 (CLI / SDK execution / kernel log):

- Windows: `4b8be4c361da4f025eb18c4c853b99dcd01befcca9e8d2f25eab37be8c29d11d` / `e4ca5964b89b84583566b6301a7d1d0833b13c357b581222016cffa444c5bf63` / `acf67a16e69ea401bc470dc718b0814727a88dbbb45a2da6abc0a4681a9b5349`
- Debian: `730ea37d8688ba244b4a13dad755e2b55b6fa4dc8c4ad7c3a8bd95eb06f88131` / `c9852440918624c9c75e1ead786fb1b8d3496dd1eeeae21d46a0417cb67ee90d` / `aecf3b1ebe3c84d0dacfac874e5d8e8da3dc05ebdb374cf34789ad876a68b3e1`

This witness is only for a deliberate Python SDK startup exception, not a generic-ready timeout, observation during candidate startup, independently monitored endpoints, or full-family qualification.

## B241: J02.01 distinguishes early process exit from startup failure

On both native Windows x64 and Debian x64 the replacement entered the fixture, recorded its PID and exited with code 37 before loading the SDK. The control request returned `update_failed` with the same candidate PID and an exit status rather than a generic timeout; the independent diagnostic showed child exit code 37 without cleanup or an SDK startup fault. The old route and instance still handled real work afterward; the following valid update switched generations. Each platform reconciled three CLI receipts, SDK executions, SQLite audit rows, process diagnostics and six source fingerprints.

Tested Windows `79aac0a4768b5317a6aa8527986ad6a5d2df5030`, Debian `967680ab23bb5c8a15ab04470f065de6282a01b1`, common tree `8157e7b0ee10251da094c28c6db1aee6a35f814d`. Raw SHA-256 (CLI / SDK execution / kernel log / candidate PID marker):

- Windows: `0b828771bac1bc8fb68ac70b87ed1284092baf24e05f967301ab18dd483dd5b6` / `9a5cf7c811aca4b3eebbc12f093a78b6ad9df4ce1fcbc5d0b9df510f01242f6b` / `115e5923004749f1ca54d0fb1a094b6b53c4839a5cf64d3535e6af77431d4b5f` / `072e71e0fb0805d23cb80d89690ebca3c389d787ef5dd8a97fa2d448866ef239`
- Debian: `aef728c45d2277bdb6383bd3ff1fabab8e399d6b652ceed6fd8e4f2a833c75b9` / `31acc60e39f9caa996ebd34f1e5698c37511827b83f1728d202c644e450ffdd3` / `a05da4f1b39dae4dadb8bfa9f947ca975db0f28023628bf0bc07bb3b074b1e75` / `2ce6b9e2ce199270bcce84a9ab65b7bb1ffe18072162eb1fa4fefbc1ebd8e13b`

One sequential early-exit variant, not an application startup exception, a half-connection, an independent endpoint cleanup check, or family qualification.

### B242: Old business route during a candidate that later fails

- J02.03 `old_instance=ready, phase=during`, PASS on native Windows x64 and Debian x64. A normal Python SDK startup hook records its PID and waits. The caller then performs two old-generation calls and two public SDK discovery reads while the update client is pending and the release marker is absent. Discovery exposes the same original active instance. Releasing the hook deliberately raises an application-startup error; the update reports that exact fault and PID, the old instance still serves, and a healthy explicit update subsequently switches.
- Separate verifier checked CLI receipts against exactly five execution rows and SQLite, pre-release witness and SDK results, failure cause/PID, same old instance before and after failure, frozen build/wheel and seven sources. Tested tree `0dd0271f4b01cb2e53d39cce35d99bf7fa1aaf72`; Windows `23a7d3382bcab474410657322f474e94b9b8c856`; Debian `e3f2939e11950f183287398618bd7b2626e44dda`.
- Raw SHA-256 (Windows, Debian): CLI `96a2815562984b3504c4a4e9bcc90ce3c2c11d6356fdac4d452f2ef9c191455b`, `7079364ff2a5445ab56281986f29ee2388640fb9f6a40954b00092aa5bdf1713`; pending witness `506ec4d7d5687c94270382ca60152468084404b768bf9bdd1e2cc03a7a8debde`, `81051a81fb9e237ac97a3672999a6a99a8fd33e56b6c49e147ecc54b9e290bbd`; rejection `6254e452fa4fc31a28aa7fe3c37c7a0fbbe7865772203ffbdbb48a8033853770`, `18c7cafa7930bc4b615dea42de48f5540c16e8a3754a0cb98462cedccd65d8ed`.
- Initial concurrent control-directory probe on the frozen candidate returned Windows pipe not found and Debian connection reset when the update session was pending. The initial run failed rather than counting as PASS; read-only probe logs `33f8fc6682460a1f2aa6ce32758e235bf56c50308a0fe4b150c618d501330559`, `75d20919d9989583b5165c7c6c5474b4d92070b4e18831bcd11b19ff751b1c87`. The final run uses public SDK discovery to measure business availability, not concurrent control availability. No claim about current mainline, success observer events, cleanup of endpoints, or whole-family acceptance.

### B243: Fresh filtered historical log query versus continuation

- H05.02 `filter_change/new_query`, PASS on native Windows x64 and Debian x64. Four public SDK predicates (domain alias, source plus warning level, phase, subprocess layer) were queried as continuation and as a fresh query against twelve imported records. The fresh alpha query includes the matching cutoff row, whereas continuation excludes it. The beta/warning control stays identical because that row does not match.
- Separate read-only SQLite verifier reconstructed exact sorted IDs and row fields for all eight paired queries per platform and confirmed the real completed query receipts in audit. Frozen build and seven source digests checked. Tested tree `7aa337ae59f82245e94c084a68602f3e88965e31`; Windows `a60280583ae026affbaad741ffff0f21ea66e9b1`; Debian `d33360adf0e631573315ea4f165d564e170bc6e0`.
- SHA-256 of raw CLI and filter witness: Windows `bc104e97bc779c9fd483cd0e80fdbbcc10dff3f4529df8cd462d2eb9b086bf77`, `ceef3f58479056d909aff06e12324377328d27206022851d88aecd88a5805ddf`; Debian `15cc0577616d073be16cf04f6ea3937ea771357d0f61e3b2236991f2e00bed1d`, `6e57d15536d26987b51c5792c853b799b5bd3490f8556cc8dac6d2325efeb064`. No claim about unimported spool records or all of H05.

### B244: Exact observer target/source intersections

- H14.01 target, source_domain, and exact_and PASS on native Windows x64 and Debian x64. Two Python SDK senders deliver four requests each across two echo targets. Exact target and source alone match four business IDs each; each intersection matches two and a nonmatching partial name matches zero. All matched business IDs carry four ordered lifecycle phases. Source-only also retains the independently captured registration history; the initial fixture incorrectly expected only business traffic and failed on both platforms until its oracle included this valid baseline.
- Separate verifier joined sender receipts, handler executions, projected events, and read-only SQLite exact ID/audit facts and verified artifact and seven source digests. Tested tree `1b2c1af50fc9888f7473c0fd2e5ebd2056249bad`, Windows `b2a3c8cd361c80c07922dce12171223f89dcedde`, Debian `088c802e7f00dca1b0083c48c47e95f8d08955c7`. Short isolated run, not full H14.
- Raw file SHA-256 (Windows, Debian):
  - client.jsonl: `f1aefd12ba475dadd1cee26e679612ff0c43c06e07cff64f0965d5ca98977290`, `e52b4d5d2db4015a6a7206455d49f4f835706421d1d10964c72ac58dbab5429e`.
  - driver-receipts.jsonl: `bf86fc17f596927e820436c6dea0511c60cc68111325d5b4c34c58ae8b7da447`, `0b83f29c56fde07b3a960db4855fd2ab11602949dc2084f37442333ab009ac94`.
  - driver2-receipts.jsonl: `a28ce8f9fdd23f669ae87e72d28e17e1b29fe850a5377b0f738be3cdc94701f6`, `adc84b19ecee0c08f5e0d5547b2c9ec853a6b78558142379af870b810721d32c`.
  - query-source_before_work.json: `e023f7d3e34d4d788cf321d8ef526632df94c2c19b2c90b769a8403722f6fde0`, `371f825f2a0fc217a99850bcb33716e3e357c9d23bd75d3e2311b8a5ed85c480`.
  - query-target_only.json: `318baaecf4733145fbae07963a8f6e307892ac83ab4cb1cf0d85f610ea08a0aa`, `8cad88a3032f206f13ffc851b6642f40ff789b92bb45412ada40740d1192aba3`.
  - query-source_only.json: `d64465d4f989c7425edcd75cd8bcaca72625eea21ad515fd6dd3c74c9632f1ea`, `7d0fc7166c80fc4136da7de76ca923ae8dd8e236f0d9db4b62a92196f43a7895`.
  - query-intersection.json: `9665efbd5602aea52ee7df9a7d1c782c09eb4732ea489a5dae8a05c2c495be13`, `780ddb905ad0b5393ebd8a34e095ac1b44fb5946701d79f68fb63ec9e2db5f21`.
  - query-other_intersection.json: `f8d34d249a5e5050d5a48ff2281873efe9bad179f4271b5ef8bdaaa20acff6ec`, `71ba710b4aacd089272f07e16d4dadb06097e8d422bce2f46ed6f89367b9757b`.
  - query-no_prefix.json: `3e9d425f7f8bffba75076ccd1a1ba3138c57569f865c3860ae23cbfd0998810e`, `3e9d425f7f8bffba75076ccd1a1ba3138c57569f865c3860ae23cbfd0998810e`.

### B245: Notification acceptance versus callback, with two registered senders

- H13.03 two registered Python SDK senders and H13.04 no subscriber / healthy subscriber PASS on native Windows x64 and Debian x64. An isolated valid Notify before any listener returns `delivered` and creates its log audit; the listener, when attached, does not get that prior event. After subscribing, each sender emits the same rich Notify and primitive Telemetry sample; all four callbacks identify the correct sender and preserve the content.
- Standalone verifier checked registration before send, listener attach strictly after the first receipt, all five durable CLI receipt IDs against read-only SQLite, three exact Notify audit rows, four raw SDK callbacks, and seven frozen source digests. Tested tree `2403b5c4974693cd87a93e474bf6d13aa0f0785a`, Windows `de2876c01168e00ef02e780cced4ddd39ae2227a`, Debian `b7c4f0f9c8207167761969fd6c8f6e93bd4d0e3c`. No claim of callback from the receipt alone, late disconnect behavior, or full H13.
- Raw SHA-256 (Windows, Debian): CLI `94579a0e1341c722043dee019ef758e8a758212fb0a00835ee0d1bcb047d27ea`, `1b9f2b1891b10dc66f8358766571f9dedbd64c918f6d6075425caf10a75b8077`; callbacks `471435ea8c48093463cf3237a9a07caf99caf935d1db1171da91936ba1b5561a`, `ee6ebcf5505e025931ebf080a87bbd867fbb1abc20ed724ecf185189553936a7`.

### B246: Valid Unicode round trip through the public SDK

- C13.01 valid_unicode PASS on native Windows x64 and Debian x64. A real Python SDK sender issued three messages containing CJK and composed accents, an emoji plus a combining accent, and Unicode with line breaks inside the JSON string. The receiving handler and terminal response preserved the exact code points. ASCII requests before and after also completed.
- Independent verifier matched five SDK receipt IDs, five actual handler executions and five completed SQLite audit rows, plus both frozen artifacts and eight test sources. Tested tree `6def9ad02006b913608a280d853b5dcd6d2e27b2`; Windows `982130ed494f6e7322415038d77d5a20e2b77838` and Debian `e9ba0021276753eea2c2c028bab9a3a365ea834f`. No claim about physical frame encoding, split or coalesced frames, delimiter CRLF, or invalid input.
- Raw SHA-256 (Windows, Debian): SDK receipts `324007ce52ff4d565aa071a866962de42a59298f7399faad03514dfb7729331d`, `ffbf215558f9db1c98675e2f5fdbaac2c3a24061c2d62fb571910239160e01b5`; handler executions `c9f2678733992178c651b2975f5ef908e2ba94d849bfe7135177a86cb08ff996`, `96061c26823b6b9bd294cf11e3148a6baafda4652feb1d14769ed5927d3abd14`.

### B247: Scope of progress termination, shared keys, and explicit detach

- Native Windows x64 and Debian x64 PASS for H06.03 terminal completed/failed/cancelled, H06.04 two_domains_same_key, and H06.05 detach. The existing fixture was rerun unchanged. Terminal progress marks done, clears waiting, preserves fraction and removes the corresponding active row. Two separate domains retain independent active rows with the same key. Explicit detach removes only the detached owner's row; the other row is unchanged and a reattached domain can publish fresh progress.
- Standalone verifier recomputed active snapshots from CLI receipts, checked live callbacks, completed business audit independently, and confirmed no durable progress log rows. Checked frozen artifacts and six source digests. Tested tree `7a2d924deab59995844c5feef3f2f19d691c1fbd` (Windows `d3cdc7ddb7a3c746f52ba669f745a3807cb8cb38`; Debian `d1a81d40ee45ba7fad8112b931f2199353620c46`). No new module or same-domain generation-overlap claim.
- Raw SHA-256 (Windows, Debian): CLI `a6a68c987c8131fb55a069076de8c5bfa7ec5b5ec8cc75646c7176f7817baa96`, `4cd44628e2abb9661fbb38d7339657a378a5ee0673d14f13411756a25105341a`; live progress `032c370d05281689525c8a1a896e8a1447b4398e407cc5d205eaa806dd6e7c2b`, `df97d88af3fe43757851059050e12bb5a28d9c0ed42f08b0b49dea2a423dc882`.

### B248: Owner CRUD and authorized cross-domain reads

- Windows x64 and Debian x64 PASS for F02.01 authorized cross-domain query and F02.03 owner insert/update/delete. Cross-domain reads returned absent, initial, updated, absent in order. The reader's own same-ID row remained identical, including message identity and timestamps.
- The independent oracle correlated 12 CLI requests, 12 SDK receipts and 12 SQLite audit rows per platform, checked final physical records read-only, and verified the frozen artifacts and six test sources. No unauthorized writes or other SDKs exercised.
- Tested tree `86f8537e00e62161f97988f4e39d02191ff9e168` (Windows `3fa29043fb4ee570b86d12db53fa0a37de4ffc53`; Debian `894bc350449bbd723efd8866c8a76c60bceef757`). Raw SHA-256 (Windows, Debian): client.jsonl: `ab0cd1c79922d8c3693d8800eeff31e9f5d9c46cd57ae730da17c309782bfc09`, `afa3471877918f15cfc94869cf5d9709df5c436d8de40dd791bae5f23c33e4c2`; readerproof-receipts.jsonl: `bf5e3e0d05ae21608a08c2cb5dec2673afb80bf84a0682402c39de8da224f9da`, `d45c47c5cb993f7ca6e133c015ad79e8f2f8756d5f92e95d7a4dd4a7538e39ca`; sourceproof-receipts.jsonl: `b02736a144580642408feb7d86bdb26a29fa0c5c03d6f9dc2edf689a31369ac2`, `1efa3fd787d2ded08efca6b98912b653d31cc7c7ddb40dd04cedb10b43948568`.

### B249: Independent instance selection by DB and config

- Windows x64 and Debian x64 PASS for A10.02. Two simultaneously available instances exposed the same business route. Explicit DB selected the first; explicit config selected the second. An unserved DB and a malformed config failed without executing on either instance. Both remained callable.
- Existing fixture rerun unchanged. Independently checked CLI receipt identities, execution files and both read-only SQLite ledgers (two completed business calls per instance); checked seven test sources and frozen artifacts. No shell-example or full-family claim.
- Tested tree `421b2724bad9cc0208d40d15af4a8fcf4fa7d49f` (Windows `d463c277109c2a85fe0de5bee962f5ac2df913f8`; Debian `9a8378310179138dd30cf0342b7ef26dfce160b6`). Raw SHA-256 CLI and first/second execution files: Windows 6c38d3b2e92aabe6cd4a3fb50e136aa288b834ac1173072cb84ca859d319faf6, 188158665813eaf89be5a7a9093c48dab91795007119807f33b79f9f24a9a25d, 3a44cb4ceeadb5d6a1ce24d61a609ce830c323f01daded1bffa0ee6f9e0953f7; Debian a237a9dcfc3e958cf922d2dca6c9d4c5ad707c398d9be2e0e1ec0263b16448a7, 1ca2a31766a2922c743bf57a53070bbfe3c8b8cd13e1e1284f1a91819747da6d, b950e2fd9bc553a6baa7ee432e6fdf0439389a3247065a338f59133ac869b300.

### B250: Plain subprocess stdout and stderr origin

- Windows x64 and Debian x64 PASS for A06.02 plain stdout and stderr. Two isolated domains emitted identical text per stream. Live callbacks, public history and read-only SQLite matched exact emitter, body, severity and SUBPROCESS layer. Structured logs were separate controls.
- Independent verification correlated two emitter receipts, one history receipt and matching SQLite audit; checked frozen artifacts and eight test sources. No unterminated line or malformed encoding tested.
- Tested tree `ed90fb85edeeeb01796e8ae4c8b66b5135818a6d` (Windows `c989baa880c8b099e2e6c30e77e256868ff215d5`; Debian `c2aecc3f79fbd868e428a467a4ca53caaafa1401`). CLI and live log SHA-256: Windows 7dcfdcdc20821d54700663f8f579b78f8795c61335ee2ae35c0fb7728822e08e, d7c5d2f9200c6159b51300a8814f8dd0d2b559617677280174d78eb7dd263624; Debian 0cf1d72780f44dda4e5e3110d91f05d4909c1a30e5695b9473f6b60d5333894e, d0c82a0900d0e0145f2acb905b112328162bb97b9fa3be5f7a01527b0e585e8b.

### B251: Isolated zero-domain control boot with a precreated C4 root

- Windows x64 and native Debian x64 PASS for A01.02 control_zero_domains only. A fresh isolated ledger and a pre-created physical C4 root start with a healthy control ping and no domain or business route. A pre-existing marker is unchanged. A real Python SDK domain is then attached; the first write and read match the recorded C4 object and disk bytes.
- Independent verification matched two public terminal receipts to read-only SQLite audit in the fresh ledger, verified object bytes, marker and frozen kernel/SDK plus eight test sources. No config-mode boot or automatic directory creation at startup claimed.
- Tested tree `4e2782c1ca6302c8474485974c67b8ebda698e05` (Windows `d185966d47a889b1003a3d1c622d8b45f44d8ecb`; Debian `deb045481b4ad1073167e243a1fec71a2f7a0ebe`). CLI / C4 observation / marker record SHA-256: Windows f44325c1d7461d1375d4e3c851ec7f415ab22210b75cb404140fbb44ab6011c5, a030379b93ef363efdf6de17ebf3dd6e5ae0e975ab31fe22452e93f863038e72, cfc2d48d482c448577dbe709ee12192ef6446d889509c4a64e7e072dbdf3e4c2; Debian d90b70bbe7a05bae22e5c580ef802ed103b4835c0affb24d568d0466e2829759, d78551490500f788866228259f5b7c9f25080186312e10e8ab97ee6025bb3d03, f911c0f70469b230a1d99599cab468b95ed29a26f5f2d026d8540a03f2979dfa.

### B252: Live full text help advertises a non-executed example

- Windows x64 and native Debian x64 PASS for B09.04, help only. Live full text help showed the Primitive 42 example and its request envelope without invoking the provider. A separate ordinary call using that envelope completed and echoed 42.
- Independent verification linked the CLI ordering and advertised payload to one provider execution and one read-only SQLite audit row, and verified both frozen Kernel/SDK artifacts plus seven test sources. No copied command execution, alternate instance selector, or whole family acceptance.
- Tested tree `0ad0cad54deae6591049de5dd575028ecda768cd` (Windows `343ff96270cd690b0470b3a5b5ce00997722f1c2`; Debian `bf075138e0ff7204d058be577b38bcc80deda5bf`). Raw CLI/execution SHA-256: Windows 7ea8e574a706a6ad4a9dc1c115b0499e5da7ed9a820c90d86beb5c7c87f5d79d, 115a953036697aed76d2e0d924f0a4b8debe2b22c4df48d293a1f54643c84c95; Debian 2102ce5dc99ce27b0b4b2076cf0f6a9e6a389bdcb886d5cac931ee4056ab9608, 74c9e692b0e94be8a909460bd89e265d956643b33ffb216242b7db2399a51118.

### B245 evidence review: Rich Notify payload integrity

- H13.02 explicit severity/params/details: native Windows x64 and Debian x64 B245 originals rechecked against the frozen candidate and seven source hashes. No new execution. Two exact SDK callbacks per platform retained the severity, params and nested values (including a null, a Boolean, and Unicode); both accepted submissions had completed business receipts and their corresponding SQLite Notify warnings.
- Same tested tree and raw manifest, results, client, and callback hashes as B245. The default-severity variant and full H13 are not claimed.


### B253: Queries after offline removal of both expression indexes

- F05.01 removed: native Windows x64 and Debian x64 passed on frozen ab9780cb. Both expression indexes had been built; the test shuts down the isolated kernel, drops those two indexes, and restarts without rebuilding them. SQLite independently confirms that both indexes are absent, both field registry rows remain, and stored values have not changed.
- The expected data-backed and params-only matches, distractor, and empty result stay correct. Per platform, independently correlated all 21 SDK query results across seven phases with outer CLI receipts and read-only SQLite audit; checked six source hashes and the frozen kernel and SDK hashes. This does not establish planner behavior, interrupted maintenance, or whole-family acceptance.
- Both hosts tested archive commit `fefbbaff36b363762a6be9d0f20dbad855dfc411`, tree `c4a57bbc65e1544fdde541973688a77402229c8c`. Raw CLI / phase record SHA-256: Windows 17353b24c67b6a951f2aca52a303250a90ee71a5dddf73c00e687e9ad4258f99, 29b79dd119506c5ff7bf06c8b867becfbade831f5f799c35580ca24bf1b994b9; Debian 876bba747b0fd7f9c6bfb5033560857ccdce61cc05d2790bf841356959a6e315, c1180d689c3a78c454946c8bd4ed8a57d688db15d8825b603311e3e2522ab0f6.

### B254: Rejected SDK registration preserves the old rolling generation

- J02.01 registration_failed: native Windows x64 and Debian x64 reproduced the public SDK registration rejection on frozen ab9780cb. The reply identified worker0.echo, the missing result_schema, handler_contract_required, and the candidate PID. The rejected candidate never entered on_start. Five old-generation controls per platform matched provider executions and read-only SQLite terminal receipts; seven source hashes and both artifacts were independently checked.
- The separate candidate withheld Ready and was cleaned up, but the public update error did not specifically identify a Ready timeout. No qualification credit for not_ready or half_connected, no whole-family claim.
- Tested commit `f906295639cda7781dcdedb3d2dd2e005a8f9e72`, tree `029e2e3521f46b95f5179ccd84e2172b2f7fa073`. Raw CLI / provider execution SHA-256: Windows a16b53a83507dda527dd3f8ad68d1f1d07f899bd9ad3ae3dfc04fd6db95f09c0, 2b3b2eae7b7ccf85b231d37193266ea5e6051bb04698a02b499c2e7fd83b56f0; Debian 71963ced5759060acc335f98a96b3bbe8b8a2189f4f621ead96f03c1be9c71d3, e47b551a493835a8cc01b8138520254d600496638b8a54c6e566d49d81f5aa83.

### Batch 255: Python C4 object identity across repeated replacement (G01.03)

Native Windows and Debian x64 PASS with test commit `46fce22c4fbb95b44c7e8a2ccb897a5075ef62f1`, tree `592be2011ef374eda2a31b7bfa96a2d11840aaaa` and the frozen candidate. Public Python SDK close and readback confirmed an initial write and two replacements of different lengths. Three distinct CLI completions matched independent SQLite audit rows. Raw physical bytes matched all three payloads, one index row held the same object ID and physical path, and the owning directory contained only that file after each write. All seven observed source digests and both frozen artifact digests matched per platform. This does not assert inode stability, concurrent replacement, crash recovery, or a family-level verdict. The first test iteration incorrectly expected the SDK response to expose an internal ID; it was corrected to read that fact from the independent index and is not counted as a product failure.

Physical snapshots SHA-256 (both platforms): `d7855d54328035641b85f5653ecaa335bf408902efee60fe015b6f3c0541ff39`. Public CLI JSONL SHA-256: Windows `19205ca025eb4013768c100d766a7cce06ce4fd801297b084cbce7095a5e4a86`, Debian `7958519e28cd866610ce6a41bc083205878d86d1c5ae0cd95b7aaa0ac7a5aaa6`.


## B256 — H06.04 same-domain rolling generations reuse the same progress key

**FAIL on native Windows x64 and Debian x64**, frozen Kernel candidate
`ab9780cb1f42c665a1dec819b45ff2c82da157d9`. The old worker first published
`roll-shared`. Its replacement published the same key from initialization
while deliberately still gated before activation. Both public SDK live
updates arrived, but the public active-progress query no longer contained
the old row, showing the replacement before the cutover was released. The
other domain's row remained unchanged. Releasing the gate still permitted
the new handler to return a normal completed reply, corroborated by read-only
SQLite. The historical log did not persist these ephemeral progress rows.
The separate distinct-key rolling test passed on both hosts. This is a
progress-view isolation discrepancy on this candidate, not a business
routing, data loss, or current-master claim. No passing H06.04 witness was added.

Identical test archive: commit `6aac0076ff7e741a15358842d182b0d7a923a40a`,
tree `8ef5d364dc9cd45e5925b6fc30a048aa3974b18e`; nine case sources and both
frozen artifacts verified per host. Initial trials also observed the
overwrite, but exited the assertion before releasing the gate; the final
trials retained pre-overlap/post-activation snapshots and completed cleanup.

| Native host | manifest.json SHA-256 | results.jsonl SHA-256 | same-key-overlap.json SHA-256 |
| --- | --- | --- | --- |
| Windows x64 | 212d94902e42171b077f04ece02eab3733bf55a7def64841a68ac8450ba8671d | 5ab331b1c2478e1c8d00bfdafdf32badbc90d3c62ba2460b6e7183f721b23318 | 644bcce1b5d6fe356bb2bff062c56d4725c556fe064ab1ca81b9f6c0894d2987 |
| Debian x64 | 09410a48a7a8cfb3933f3c7cb3f5fcb58aa4091af2af2c7a3376b45f9ced8b72 | 0d6591c5810b5a0854ec61bdce51a68cdc7971d72e61bdae121d51cecf1daa36 | dbb6e9ca68e8ae60f02cb8e85589d97a22069438502cfb87d47261066fa53fbd |


## B257 — Schema diagnostics and historical check boundaries (A08)

**PASS on native Windows and Debian x64** using the existing `schema_and_history_checks` case, test commit `6348301a4f349ae6dec49bfb3dd42d564bdbcc01`, tree `a3dca026edcc2c67f504fdcc499f9100661c431d`, and frozen artifacts. The clean copy passes the checker. Adding one synthetic column to an isolated audit-table copy is flagged by the checker and refused at startup. The checker reports an added column on the domain-table copy and leaves it alone. One malformed historical audit JSON value is reported by exact message ID in explicit check mode; ordinary zero-domain startup still answers its control-plane ping and leaves that history row as-is. A separate verifier cross-checked six sources, both frozen artifacts, raw CLI outcomes, and the original and copied SQLite tables in read-only mode. Missing columns, unrelated drift forms, repair, and complete boot-time history scans were not tested.

| Native host | manifest.json SHA-256 | results.jsonl SHA-256 | client.jsonl SHA-256 |
| --- | --- | --- | --- |
| Windows x64 | 7646412ab8631b7b62b61cbcf1edfa049a5b34cf796a8cc39ccd59336246b9bf | 887d985aba7f4940a29d876315e22a654ca6c77bfd8d3829dfaf5ff2953c5f34 | 9280bb7716200461dba5c1c40ad03d718b44ceb5efd7d5d04e3b9a53f00428ea |
| Debian x64 | bbc5324f504e66e0ddad3338c6c3a027a725f20e80ccfabb3f6e8a6ac356e4fc | be485fe9360128c4d123e137e4b1d5ff2d40e73e49bf1b215fbd84251a04d201 | 42ec9652844ce44859fea6b98d6f1f3fa1ee347f522453d7410a6c50fbe24d9d |


## B258 — Old in-flight result keeps its own contract across cutover (J03.04)

**PASS on native Windows and Debian x64**, frozen candidate and identical test tree. A gated request entered the old Python handler before update. After switching, a new request returned the new schema while the old request was still held. The old request then completed with its original message ID and old-schema result. Independent comparison of CLI receipts, five recorded handler executions per host, and read-only SQLite confirmed one terminal row and one effect per ID. Eight source hashes and both frozen artifacts matched per platform. This is not a transport-failure or whole-family verdict.

Test commit 3d97db6ac4c24597da59d1c611a0a338ddcd46ff, tree f4213cda79d69243a660824fa97dcfd4b35f925a.

| Native host | manifest.json SHA-256 | results.jsonl SHA-256 | held-caller.json SHA-256 |
| --- | --- | --- | --- |
| Windows x64 | 4fae146779e7173af0e8a8b2e35317f0236985557e120dd6303982ea770860b0 | ddf6b39021664f99c62b13f631c5487dbead685d51bbdc068de49a61a8438695 | 65ec7fc6fba8860400f45f3a0bdd84065554b748b33497ed97347332dc611299 |
| Debian x64 | 624cd0cd97260d1e9fa85389f5568a8b1261f0da6ecf220f60e99e6f3d074e4d | 65dc7a1c5d22336aa8578e8412062f259d82af72f7fd2221e45b3b4f2bb57891 | 9d853c431745d8b10bc4706bb192ffd897669e3aa19c9d5765011a2fb1e42d56 |


## B259 — Separate ledgers and local endpoints with identical domain names (A10.01)

**PASS on native Windows and Debian x64**, test commit `59ccf16b4cc91955ac2c07dd06a0e8d8d91822e2`, tree `fea26b33fb7a57ed41536e395123b927344363fc`. Two zero-domain kernels start concurrently and each attaches its own `worker0`. The two writes and subsequent reads stay in their respective ledgers; stopping the second kernel removes only its control endpoint, and another first-kernel call still succeeds. Each host independently linked five raw CLI receipts to read-only SQLite and all three handler effects; two endpoint names and all five message/logical IDs differ within each host. Six source digests and the frozen kernel and SDK digests match. This covers the database and control endpoint axes, not object-root writes, TCP ports, same-sequence instrumentation, or the whole family.

| Native host | manifest.json SHA-256 | results.jsonl SHA-256 | first client.jsonl SHA-256 | second client.jsonl SHA-256 |
| --- | --- | --- | --- | --- |
| Windows x64 | 7642d0b1bbb9bb774bfc3963b8c2548822e6f4c668841807a01d3c2e43a0fcba | 49b3676fa9d3356cadfd6f5169c3843b64f2358487b85c3afc8b3c1138094058 | 34bb20a7611f9931b81251c517759c41153aee3ac2cfaeebe1f60228dd3e90a2 | 8737f0676b69a5d8e05352515fa785c9273569687271935a7c3b4918fade2401 |
| Debian x64 | 852500ae57e276c4ccc0ce453f981aac4ce041f55e90171064124480fbba99ee | 1b19f901d8cb0cd84a1abcec5035304d5e3d80e45bc34eb204da40588303ae95 | 9c9f140f9b17358c4ac147d2c225196cc6e75b84ad9653b1a48ddbae41a6e7de | 2f8e5ec3822b12b7d3aa1d99413d836acecc6ff33ab92f64165597bc81f437b5 |


## B260 — Notify subscription after explicit subscriber detach (H07.04)

**Windows PASS, Debian same-source rerun PASS.** The original listener received a notification before detach. The one notification emitted while the original process was stopped was acknowledged and present in the read-only SQLite audit, but no callback was recorded. A reattached listener with a different PID received a fresh notification without replay of the missed one. Seven CLI business receipts, ordered control results, four SDK callbacks, three durable Notify rows and seven source digests were independently checked per successful run. This is scoped to Notify and explicit stopping of the subscriber domain, not SDK self-exit, all stream types or the whole family.

The first Debian run failed before the detached-period notification, on the first post-detach `control list`: `Connection reset by peer`. The subsequent independent cleanup command succeeded. No source, artifact or test changes between the attempts. The initial run remains a control-plane anomaly of unconfirmed cause, not evidence about H07.04; the successful rerun does not erase it.

Test commit `55ad70e0ba6fa291824b22974a0e7e1f3c31b0f8`, tree `ffae91a4a6b06738c80aad62cbbf9e83089b46ce`.

| Native run | manifest.json SHA-256 | results.jsonl SHA-256 | client.jsonl SHA-256 |
| --- | --- | --- | --- |
| Windows x64 | 929133936c5f0e6cb4ee8877f76ad79276acfd0c76de6175dd6afa3f79f0e96c | 12bae8fd8c55c9dc3ce19657f15778375be748c5a547850928f680bc4b0e417d | 096dfcc842d3ca2595d7f55642a8fd371106c91266c5f41da8ad9f173e994545 |
| Debian x64 rerun | 72589bae6e9361c4e5e0d0d2e846eb5cc016b181d7a36bcff55e3b9d7edbd4c2 | f7014adda1fb01fed34bd08423c11104c78784015ad7c880e8694380273a3f3e | 7908e554745a6cf7c8f4d29035dedb3d6a4ea3e974d18d7b5c08f662b6bbe94c |
| Debian x64 first, not accepted | 5ad8044cc5f078a10fccff683e218eb59f7236a419f0df72d430b6859dd036eb | 1ba42fbf2a7aa3920d22af9422b0435f957b6e8cf6e4231c473b0025fb8b5094 | afa278c78b2c678941e2954cef3d881569c8a9fcf0e0af0ea3b7aeb80a1596a8 |

| Successful native run | listener-detached.json SHA-256 | system-events.jsonl SHA-256 |
| --- | --- | --- |
| Windows x64 | f15f3bbca3fc09dd6f51c8c7ad0a3a4e7a9337c7bc9527766a87eb582495e6a6 | aec27b78b9f097791c3f12381dbe6c7b201c07c78837eea553f06b82848b4cea |
| Debian x64 | 6431560c78a3a4b1b49b3c715856298038dd5a75eba615a8a4c745ae340907ee | da34f66c045c24e949c1cd1f65e4774c2220112e9f7f641184b446b569fc10e9 |


## B261 — Normal startup rejects missing audit.data (A08.01)

**PASS on native Windows and Debian x64.** A normal headless startup with the isolated copied ledger missing only the required audit.data column exits nonzero with SchemaDrift. The real business receipt preceding the copy identifies the retained audit row. A separate read-only oracle compared expected/actual schema in the diagnostic to both physical schemas; the retained audit row's full surviving projection and the business record matched the intact control, and SQLite integrity remained OK. The control passed the checker; no claim is made for other missing columns or the entire family. Six test source files and both frozen artifacts per host were checked.

Test commit e78d8a06bb8306548d9500dc2d82d47f77ab55e2, tree 8e28c8c9aba7c92abd2396a916ef2484c914c498.

| Native host | manifest.json SHA-256 | results.jsonl SHA-256 | client.jsonl SHA-256 | missing-audit-data.db SHA-256 |
| --- | --- | --- | --- | --- |
| Windows x64 | 0760350f209b69eb1372a074a0c40624acc01d0776e1692e9fe8966944d1d6f4 | b593d6290a37f04d18c5dcd75b71de83c2144b20fc26a075643ae9a4ff851fdb | e2b4f657a8662cc570b6166373f5b44696d75b2e73c54c1f722c99d94cdd37da | 87cc5fd7863fc75d3654d529419ce3ebb533db59c0beccc414a9c9f2cb4d15a7 |
| Debian x64 | ff66d6e190ef29423e61ca54aa89b032e9aaac46ff3c7f6ab8a1e79b56ab1c04 | 42af12e8b9d4a43b4a464a5344464ae2694b0e021165e5eed125265137d77910 | 7ee8fbff75254ed49fbb9f02088c4d65d2c8b05f8f96801b3b611401b5e924ce | a8e03acaad957e046b21ea2ab10261d83c7223ca05400b37f34c02af46ba5a40 |


## B262: Separate handlers each register multiple message types (B01.02)

**PASS on native Windows and Debian x64.** The Python SDK fixture exposes two handlers, each with a disjoint pair of message types. The four valid calls each execute once through the declared handler; swapping target/type across the two handlers gives an explicit contract rejection without any handler execution. Prior single-handler and mixed cases remain controls. An independent verifier matched 11 raw CLI receipts against the SQLite audit and eight actual handler entries and checked the live full catalog, eight source digests, and both frozen artifacts per host. This does not cover overlapping declared types or other SDKs.

Test commit d05086e597e0f08bf92d48fb9721f76864d185a3, tree 77dffb3a2413ae4322866785486747f276c23a88.

| Native host | manifest.json SHA-256 | results.jsonl SHA-256 | client.jsonl SHA-256 | entered.jsonl SHA-256 |
| --- | --- | --- | --- | --- |
| Windows x64 | 848599f5599508241315a0217b1aad2a0e10ef33caec3a96c8921754ff89bb8d | 80553f9a8cad5ef7e0b5a335ee4f2e366d2eb504f6076c6a1ba883e21dcdf3fd | c517f20668456952ce6b517fa4fb7b901a12cff1979e2f030c8a38de945963fb | ee245a4d2e92dcccf55e448773ff0b962caa3bfcbbc7dd2e19d899635b744dd9 |
| Debian x64 | 7201f833f7cc796276c26c70024647b17c96b69a58c7a0323f681998db627cc2 | 15cad7388ccf5ee26795c0283ee874acf57bf7cd2c1b89385f44c5837ddc863a | 875175f26591ffef1392508cc5e8c525f4d836e43f464467b87adf648dc3753b | b8a926c75fdd18e641d4ad5607c59932ab18a19d111833b76e1b1a78fc8d0181 |


## B263: Handler availability and reattachment (C08.01, C08.02)

**PASS on native Windows and Debian x64.** An ordinary CLI call to an absent route, a worker held before registration, or a just-detached worker is durably rejected as target_invalid. Active controls execute once. After a same-name reattach, the catalog shows a different instance, and only the newly submitted legal call executes on it. Independent verification reconciled six raw CLI receipts (four rejections and two completions), two execution and two effect records, ordered control/catalog replies, and matching read-only SQLite audit with no live or outbox residue. Nine source digests and both frozen artifacts were checked per host. This does not claim concurrent registration/unregistration or whole-family acceptance.

Test commit e165f74e49b6c3883b34953a49a08ceaa3ca250b, tree 574f90f501b98274c009b7eecf7bed0119b93d81. Reused the existing module without changing its source.

| Native host | manifest.json SHA-256 | results.jsonl SHA-256 | client.jsonl SHA-256 | new-effect.jsonl SHA-256 | old-effect.jsonl SHA-256 |
| --- | --- | --- | --- | --- | --- |
| Windows x64 | ca5d941f3e808cbcbf90f3d06a2e8bb026488b53289f9e5abc0d29d850d682b0 | 916f31c47b6f3fdcb4ecac29fa9fe121a335697e7573b916f532a7f1c67e0ee8 | d00198e72b89e272f44b57ab14ca74123bca327541c32ba7ec71c6e120d7ff9f | d68ac18987b222c5e8290f2b500bfadcaff066096335c11f163a19a5451c803e | 41c7d4a79e77f0b6cb4a423ff7e98fe605ebe15f42748532c55dc4decf934493 |
| Debian x64 | 288dff756b3c1ceb85b00ea3b173f3728dbb4c1b011a922e07214149ed4e7605 | 2f0b03e8a3a3dc7dbdef5a9f89e4a79e1a70dc922d7d5433d8d7745249f3d497 | 313be1ebe9b643f4226bce2c322d43cea75f782449e801f800ec3add287dc537 | 5ee66c1662a4d615f33af5f5f51053121d08a95d525219be50fa436497b2b350 | b5d7e5149d579fb54b317dcb33b0bd19b55c4c8b3e3fe104467a006d12e89a24 |


## B264: Public log history at the journal import boundary (H05.03)

**PASS on native Windows and Debian x64.** With an isolated main SQLite writer lock, one ordinary log was committed to the separate spool and the public Python SDK query returned only the already-imported control log. After releasing the lock, the import cursor crossed the exact pending sequence, the spool entry cleared, and the next public query returned both logs exactly once. A separate verifier reconciled the two raw SDK replies against the phase-specific SQLite readings and final read-only main and spool databases; seven source digests and both frozen artifacts matched per host. The initial Windows fixture omitted a required handler declaration and was rejected before it ran; only the corrected source is credited. Not a claim about other SDKs, crash cutpoints, or the entire family.

Test commit dcbd516484b7739d0f7b754d91a4479ecada86cc, tree 438daf30deb37ba366dcdb84002062e93eaadb5f.

| Native host | manifest.json SHA-256 | results.jsonl SHA-256 | before.json SHA-256 | after.json SHA-256 | before SQL SHA-256 | after SQL SHA-256 |
| --- | --- | --- | --- | --- | --- | --- |
| Windows x64 | fc846ba1d5385fea66dd4a2c3470bb9339b3f53f43d5d007a00bd6ac27d7068b | 0d4e098ba219283b2e0904589dc02c2b0c84df6f9fa9872ff27d20d52efee5e3 | c93eadf02af62a958c8a710ba6a14b84b33fbeebf18f481dd4e7a6f7e441e219 | 2e348156adef2ec575d3e1365d76e9e5e7e4df778db961d29365ed3e9f398893 | 38028901a12ea3ebdf5826cc3b9a2828dee681c7faa1049909dab08e651a8f2e | 4beeea0c5d660189cd3380d54da62ec15f99e60e7e19a6519d3bc0cd8865a992 |
| Debian x64 | 28488e831bd68cc3e77aa70ed5dc7bf5b3cc12260f35bcea2d450c7dbdc53912 | ce499c12317b8a532d6037ad9532ddef35e55bd9685be5fc5293ac5356798a92 | 65141dc6235c2cde057048b6f77c5fec231565d553853c248e133dad52e4e0b2 | 147161a879273b7468518fa21d07171b0acaa04b78982f9b3190f8cd08e7abed | 0f25198b3921319251edb9759e3d42478cfb4a7378f63f52862c8e9fa0700c77 | 6ab114f69ab6b41a8f657a361dd34c4aa56d401785511ae9fc66cc2fcea052a2 |


## B265: Generated CLI example round-trip (B11.01–B11.04)

**PASS on native Windows and Debian x64.** The generated PowerShell and POSIX examples preserve single and double quotes, a backslash, Unicode, nested JSON and the original message type. The fixture executes only an exact expected benign example after substituting the documented database or config selector. Two simultaneous isolated instances with the same target each execute just once, and reading help does not execute the handler. An independent verifier matched the exact displayed payload command to the script, both CLI receipts to actual execution records and separate SQLite audits, and checked six sources and both frozen artifacts per host. No inference about other shells or whole-family acceptance.

Test commit d2a3276e5397264b7c3ff95733d84da4b8ab094b, tree 57e41380c0a87130576a1876c1a3090d20da6591.

| Native host | manifest.json SHA-256 | results.jsonl SHA-256 | client.jsonl SHA-256 | example-db.json SHA-256 | example-config.json SHA-256 |
| --- | --- | --- | --- | --- | --- |
| Windows x64 | f6c8c8ea92d5d5241e0549b41caadc8ae7474f280803457ea5e5aeadf14d5b25 | c7e40afc6f7dde0cb7c9f7b6511105bd2354a4569db249c4fdcf7a7cb13e65ab | 05f5c2646b00695810f38900f1e706ea4f8eea522df5143ff91078e8f7ab4d58 | d33c1adc12a0b150a2fd376181e11c03501450f9bfa0b509a3c0e934a1fedaad | 3f0fcf0b4201f3bc25a02ae4c79db7f2d4766c463a306c528493c2b60fcb1665 |
| Debian x64 | 636326898f44c6db397f06de7b9bc6bf5a63eb17d89eef3d050555e9980a3ad5 | 0cee2f9513000cbee36d04902197da74861e212a7ee2dd008dc1d4aebd04d783 | 1d9752b4df8cec3d79652b63fb304be59ee30a7f83ba3a37671f600562bf6c00 | ad02ce79328f94bbcab073f5ecb84475bfb8d4bdf307c151bf777a36374faf82 | b83b6b1ad0b05e675ee49e82148c399fde71ee8cd5977f2adc3d1f506c6fd659 |

## B266: Record and field metadata rollback during field registration (F06)

**PASS on native Windows and Debian x64.** In an isolated database a field-registration statement aborts an SDK upsert after the record was written within the uncommitted transaction. The SDK reports execution failure, the independently read row and field metadata stay identical to their pre-state, and the field remains absent in SDK queries. After restoring the fixture, the same process successfully retries; the SDK result, stored row and registered field agree. A separate read-only verifier matched eight CLI/SDK exchanges and eight outer durable audit rows per host, old and new SDK query results, the final stored row and field, six test sources and the frozen artifacts. This exercises a statement abort, not a failed COMMIT or a power-loss window.

Test commit `e94b81d606e8c5199b52701f1a3396e8b2ae1dba`, tree `2edc018bd3572b783cc16306488d082e431f4013`.

| Native host | Manifest SHA-256 | Results SHA-256 | CLI SHA-256 | SDK receipts SHA-256 |
| --- | --- | --- | --- | --- |
| Windows x64 | 18575c8b7411897cb35ba8a0008044c48e2b6df04a4e143905a01aa1e605def9 | 2c38faf1b1110af3d175b998de7b6be5dac221c962310c72e16450e7618b78b6 | fe5ccf6ec9a2282fbdfab7d261ccf170bd1aef73b7c137874c580930316e9eb4 | e8b4d2911b1b0c919e01ef9c168abf41cd0e76d723398578f75d90a7d3a6068f |
| Debian x64 | 59b1c14f1c1d6934c5c7f90bd74e8a63fd88354d9ebc8e0c2712edc865461df1 | a0422c10ca6c30deaaea16dba07ae09758ca62696eaec536a0b060ddec5c745c | bac81d306373bd2f2608f26c4438cfab8b9c098d0b9c03036dbaeed569ec9699 | 83ea934e303ed083b309a32c55a4c0b58aafcf3a5135db7b91154c7e39f80061 |

## Batch 267: Submitted peer work survives normal Python SDK shutdown (L05.01)

Native Windows x64 and Debian Linux x64 passed against the same frozen candidate and eight case source files. Both CLI receipts and an independent read-only SQLite check tied the source's publicly returned child ID to the target. The target reached Started and was held at a file gate. The source called the SDK's normal shutdown API, reached the close callback without a transport fault, and its route and native process were gone before release. The target then recorded one effect and one authoritative completed audit for the original child ID, with a successful control call afterward. No controller-induced detach of the source, pending waiter claim, abrupt transport failure, or other SDK/family coverage.

Tested `6b28268d86abae7d940b2e5c48dc9af7e9776ee6`, tree `9558a033cf21e897e5fb29ac3138fb77a2fc4c2a`; matching source manifest digest `ef507588f6dac5437f4c2fb80a7804f54e4c8285cf4844257ed708255eafa440`. Manifest and result digests are recorded in the variant witness index.

| Platform | Raw CLI log SHA-256 | Before-release snapshot SHA-256 | Effects SHA-256 |
|---|---|---|---|
| Windows | `6f2ac2c4d00a24e27280b962f03dd4ed41d273dbf45c0f9526b8055834ed218e` | `2efdd7b7bf59998a47f2c7e12284aecdb2d1d90c3662a32e38ca9564c46b449d` | `2fe7318240202371c6c45791c2eca8b00f9d932475739d1f8f7427fb740f0ae7` |
| Debian | `7d5010886a1ebfa996f2c579772ea52fe8148816430da3b7f1db5187148a8ffd` | `5b16d74f98f4e4399abe5a3eb25c53830d53b86cb9cd442dea15a5ae581160b7` | `5919d9ebb608bcb36905a03415e6b398e7d3e763dc3599e52abe7cccf6e3801b` |

## Batch 268: Mixed registration leaves no partial route (B02.01, B02.02 partial)

Native Windows x64 and Debian x64 PASS on the frozen build. Reused `registration_reject_atomic` at `fb2867c772eb30673715ad3b05eac764b427eddd`, tree `475ba09d2155ff515a5fcd85ef262adc6d1e52f0`. A synthetically registered Python SDK domain submitted seven ordinary mixed batches: duplicate handler name, duplicate message type, empty purpose, zero version, missing schema, missing example, and invalid example result. Each returned a distinct message ID and the expected structured diagnostic. After every rejection the same three original routes and generation remained; an independent control-plane listing before and after was identical. The prospective new route was rejected by CLI while an original typed call succeeded. Normal initial valid-only registration was the positive control. Independent verification reconciled three outer CLI calls to SQLite, preserved seven nested results via the SDK response, and checked the frozen artifacts and six test sources. This covers the invalid entry in the last position only; it does not cover replacement of an existing route or whole-family acceptance. Raw evidence fingerprints are in the witness index.

## Batch 269: Normal reap success control (J08.02 partial)

Frozen Windows x64 and native Debian x64 passed the same `supervisor_normal_reap` source, commit `6e5698f51907c5d30c9eabeef54118c22b9b6623`, tree `b67b6d7d691c956204e8c5dde1cec363c8d65ad1`. At the successful detach return the original process was no longer running (and its proc entry was absent on Linux). Immediate same-name attach obtained a new PID and instance. The sibling route and generation stayed unchanged. Four CLI completions were matched to four execution records and four read-only SQLite terminal rows on each native platform. Seven source digests and both platform-specific frozen artifacts were independently checked. Only the successful reap control is covered; no interrupted wait, wait failure, held gate, or whole-family claim.

## Batch 270: Telemetry events and reserved controls (H13.01 partial)

Frozen Windows x64 and native Debian x64 PASS with unchanged `notify_telemetry_semantics` at `3ea3b8c93ad16486806e54e0588348795346cbb7`, tree `bcbef77f816937402528be96c3ee951f7b8f4f48`. An independent listener saw one object and one primitive telemetry sample, carrying exact values and the producing domain. The two documented subscription controls completed with subscribed/unsubscribed outcomes but produced no telemetry samples on the listener. Independent verification compared the exact stream and reconciled seven outer CLI results to read-only SQLite audit rows on each host, and checked seven test sources and frozen artifacts. No raw protocol, other SDK, family acceptance, or durability claim for telemetry. Callback streams SHA-256: Windows `aec27b78b9f097791c3f12381dbe6c7b201c07c78837eea553f06b82848b4cea`, Debian `da34f66c045c24e949c1cd1f65e4774c2220112e9f7f641184b446b569fc10e9`.

## Batch 271: Alternating rolling-update outcomes (J04.02)

Frozen Windows x64 and native Debian x64 both passed with test commit `11c7be06bd7e0ba1d0cdd8e465d344808df9c98d`, tree `4785a94326bb802af8d8abaffbf3bf1e78043e15`. On one continuously mounted Python SDK domain, the serial failure/success/failure/success sequence realizes both three-step variants. At each rejection the serving PID and route instance stay unchanged; successful updates switch to a different PID and advance the route instance. Five actual calls, fixture execution records and read-only SQLite terminal rows agree on each host, including which generation handled each call. Independent verification checked the four update receipts and the six source digests and pinned artifacts. This is not evidence for simultaneous updates, transient states inside an update, or family acceptance.

| Platform | Control and call log SHA-256 | Executions SHA-256 | SQLite WAL SHA-256 |
|---|---|---|---|
| Windows | `e81b620bbceda1ecadf771a3e24eb84440ac31187979fe363441565f3f97974c` | `e2fb5292f585f973bc1281e4e35ab20a054429f6775bab19ea3bee48518fdfcd` | `b3353d02f85aa6d30f984ed2002047f62d91c9da66e6cf0e973eca0fff70f74a` |
| Debian | `725c5970ad57b26dfdb361aa27f65633b6e24801cbb7e1f5842a02cdd4449ed7` | `01e52ff8b087d52fbefc82697704245c0841de88b1cead77824f9145118fd253` | `09b0979b6744d40a565b1a3f008fe2e081a035d86dfe02822a5bbac735244f44` |

## Batch 272: SDK send/wait across all delivery policies (C01 partial)

Frozen Windows x64 and native Debian x64 passed unchanged `delivery_policy_trajectories` at `70be79ba5d3acbbf91b4ea26a6b0adbc8bee540c`, tree `1e5777b2ae390347f250bfff7e588a413d6fefb5`. For Durable, Volatile and Ephemeral, normal Python SDK send/wait kept the same ID from submission to outcome. Success and business failure each produced the ordered sent/received/started/terminal stages and one actual target entry. An unregistered target had only its applicable terminal and did not execute. Each host independently reconciled nine outer calls, nine inner results and 27 SDK callbacks with submissions and six execution records. Read-only SQLite after terminal contained the three Durable inner results and no transient inner audit, live or outbox rows. Inflight assertions ran, but no standalone inflight snapshots are credited here. No direct request API, other SDK, or whole-family verdict.

| Platform | SDK callbacks SHA-256 | Target entries SHA-256 | SQLite WAL SHA-256 |
|---|---|---|---|
| Windows | `492ea367ce4ec4490576a2436b1c461d46a1c5c152d7231e5f81548699eacda9` | `7604ca4bc76a7060133f91e96ba45bd0d85901f420cd61794d22f924f934e578` | `7975a23c8b4b0baf7e98921338df1c8877d02ec3db68baf86dbda327ad451547` |
| Debian | `6edc7d94e64dcccc262c2930d580e265e2915fc59a03832bc0eae8549315744d` | `3191ec2bbd45980f83b673bf2495e2d66e052d7c26bf62958867c94f92e79717` | `e700fc182b92f6fafd291db6643ff56e9b72fbb8c9a846bb696786884daebcc1` |

## B273: Existing native witnesses mapped to A10.03

Re-audited retained B159 and B199 Windows x64 and Debian x64 records against the frozen build and the original tested trees; no Kernel was re-run. B159 uses two live instances with separate control endpoints and databases. Each database has only its own business result; both first Python SDK calls use sequence 2, but their logical and message IDs are distinct. B199 reuses the same database after controlled replacement with different process IDs; both ordinary first SDK calls use sequence 2 and both distinct completions survive in that database. For each variant and platform, two real CLI results, receiver entry/effect records and read-only SQLite terminals match. The existing B159 and B199 witness entries now carry the corresponding A10.03 variants with the original run fingerprints. No simultaneous sends, shared database between live Kernels, replay, or family verdict.

## B274: Repeated public QueryLogs over fixed committed history (H09.01 partial)

Native Windows x64 and native Debian x64 passed the same test at `e8ba79c56184105b6b4e82ce18a4d8f753394ce2`, tree `3bc24f6a5358aaae89898dffb9a2bbfc1b0f3ef4`, under frozen `ab9780cb`. A Python SDK domain emitted 2,003 numbered ordinary logs; four distinct QueryLogs calls returned the same ordered 2,000-row prefix, count and exclusive continuation ID. An independent read-only SQLite comparison matched all numbered rows, before/after snapshots, and all six CLI/audit outcomes per host. Seven test-source digests plus the native binary and wheel digests matched on each host. The limit-one request is an in-run control, not a separate one-request acceptance. No concurrent writers, other SDK, or whole-family verdict.

| Host | CLI capture SHA-256 | Before and after snapshots SHA-256 |
|---|---|---|
| Windows | `5d293593ac4b216514bc4167134ca7096742a9313e939d2f1b45b5e4164e81ea` | `b2e0720bc16638ee636bb75108b5c88cfef392bc62882d3d0db463f4c2530210` |
| Debian | `7d58dd168185f7ed985b394758e84e8fa1eb46aad0c17e2e8e5741591c6b2390` | `ab8815ec859543dd515b07eb597c3fcc79d30ea5e6fa01b2117166856dae3917` |

## B275: Public supervisor transitions (J01 partial)

The Windows x64 and native Debian x64 runs passed `f0d7fda63498342df917658a153d6993a220262a`, tree `1d55d1762b8ff64db1623010455b2f81c47c8615`, under frozen `ab9780cb`. An ordinary Python SDK manager stopped a registered fixture, then started, restarted and updated it; attach supplied the initial active fixture. The OS reported retired PIDs no longer running, and each subsequent active generation had a distinct PID and incremented route instance. Repeat stop reported `was_running=false` with no route recreation. For the unregistered name, stop was a no-op; start, restart and update reported the applicable unknown-spec failure and did not add a domain or route. The original detach evidence is not counted again. Ten control list snapshots, four actual entries and sixteen outer CLI/SQLite audit results per host were independently reconciled. Eight source hashes and native artifact digests matched. This is sequential, not a concurrent or whole-family verdict.

| Host | Raw CLI SHA-256 | Lifecycle checkpoints SHA-256 |
|---|---|---|
| Windows | `315f9c702ee4bc0e81f1b8c29f1f2e10267543282424225a80edb7919be96ab1` | `cd6d7425a42fd892b6d9110ba7af7e9181f743423461f0000568a7ecc2f6f37d` |
| Debian | `425567ff77d8c76f05f3ed6178728de81a69a59c87f8c6181353f055bf68f442` | `ae19756e849f7155be1c16c540a522928e35577443afe10ce825caf20dc79de7` |

## B276: Isolated storage record statement aborts (F06.01 partial)

Windows x64 and native Debian x64 first runs passed `8d040aaa8a0b3afe9d67d8df85ac3fca001c880a`, tree `d5562b0ba4565c40fb5f7da77c57273f303838d3`, under frozen `ab9780cb`. Isolated SQLite after-row statement aborts during ordinary Python SDK insert, update and delete emitted three distinct failure markers. Each preserved the complete pre-failure record and field snapshots; public queries agreed. Removing each fixture trigger let the same request succeed via the same process, without changing the control record. Per host, an independent verifier reconciled 13 SDK receipts, 13 outer CLI results, and their persisted outer audit outcomes, retained pre/post snapshots, final read-only SQLite state, seven source digests and the native binaries/wheels. This is statement abort, not COMMIT failure, process loss or whole-family acceptance.

| Host | Raw CLI SHA-256 | Raw SDK receipts SHA-256 |
|---|---|---|
| Windows | `15609912b3cb45f3437d77f03021f8a22b6ae59ac0cb55af45878fd0845b9fc2` | `65e8fb7b3efb1e33a6d5a0d0b56627f9b89f7a54dd386693f4c7b8ee10ddf2e8` |
| Debian | `2b649b79cf24fd260fa968d0400b803be01318741e8bcfb59f7d5ed409aac644` | `8b8e0c96b0fa1570372e239cf4240a918e3b17b9c0594a9ddf9ffec7566c675b` |

## B277: Accepted log identities under a held main database lock (H02.01, H02.03 partial)

Windows x64 and native Debian x64 passed `32d9e0280b633150c4ca276b7bb35568fbe86b2f`, tree `65b729caacfe2f907364c2e6ca910630fccf4e0d`, under frozen `ab9780cb`. A competing writer saw SQLite BUSY; the independent WAL reader recorded all 12,500 accepted sequence rows while the main history had none. After unlocking, a separate verifier reconciled every accepted identity and multiplicity with seven real SDK history pages and the ordered, read-only SQLite history, and checked the import watermark and empty fixture range in the spool. Reads occurred after observed drain; neither a read-triggered drain nor an official flush is claimed. No crash, latency bound or whole-family acceptance.

| Host | Raw CLI SHA-256 | Locked WAL rows SHA-256 |
|---|---|---|
| Windows | `7b672fb52e9389d9b705dc9e355a38d265c7636083007a2cd3ab280fbae5cf76` | `dc60f68ed3c60f01cde37afa469e3684ed09d49dd1f23cbc8f85d3b352cd5fde` |
| Debian | `23b55f6028d3099e2a539b110bc9c00c6f06408f6f4f4c99c9406ae4277a4f80` | `3785a379c29979e9b8c377bca3c0e8bd9bcdaf87ede9875b531e74bee985a301` |

## B278: C4 unlink failure and successful owner-local retry (G06.01, G06.04 partial)

Windows x64 and native Debian x64 passed `b0767c72e10ff3e5539cee67e267b3acb0d7bd80`, tree `e7083fb6f32cd0387ef06d3526880f2393ad06a7`, under frozen `ab9780cb`. An isolated fixture provoked a native unlink error (Windows 5, Debian 21). The Python caller retained `execution_failed/object_unlink_failed`; the fixture's outer call completed so the inner result remained visible. The index stayed identical on failure. After restoring the file, SDK readback returned the original contents and retry removed both the file and index row. Independent verification matched four CLI calls to read-only SQLite, checked final integrity, and verified seven test sources and both artifacts on each host. The initial fixture let the SDK exception escape and recorded a generic outer error; only the corrected dual-native runs count. No rename or stat fault, disk-full claim, or whole-family acceptance.

| Host | Raw CLI SHA-256 | Before/after index SHA-256 |
|---|---|---|
| Windows | `cfc57b31ed5b4d39f2f79434a27cb57f439d888f508c2b42baa281f5a2c2e14d` | `7fb275b8d0e384699311e6f7b9aeca3a561e2efafdc714979642746e1c6ce636` |
| Debian | `734e5f92ced9119c90431044971413449947f164662d59cb998e597ee1aaadcb` | `c330c7461baa5cf9d096b0f3ab2526aecd8f08d4a217e8f24f63917076076ee1` |

## B279: Final business receipt on natural target exit (J09.01 partial)

Native Windows x64 and Debian x64 passed test revision `05c11b5c9a954a3063849371abdadb2e3a8155fc`, tree `1441e0c59b3a422bd3530df3625cddb383e8b1cd`, using frozen `ab9780cb`. An SDK handler records its entry, emits a single complete result, and initiates ordinary SDK shutdown. Independently check the retained 4,096-byte payload and ID against CLI and read-only SQLite, the attached PID's exit and route removal, late target rejection, and an unrelated worker's success. Nine source hashes and both frozen artifacts were independently checked on each host. No faulty frame, transport close while the process is alive, strict receipt-versus-cleanup timing, or whole-family claim.

| Host | Raw CLI SHA-256 | PID/route checkpoint SHA-256 | Handler entries SHA-256 |
|---|---|---|---|
| Windows | `a9b4b25633e4bdae5d2bdcc9fcdab447d5dd4b77b0cc5b42c1fbdca4ed50b7ef` | `dc5fb0c78228f39d9b8902b0aa3192901f506436ba6b2ce42e774c0994a55d54` | `0b3d91aaa2bc0a43eac2b3ea27b02f7e57cd624b62c1b420d5028d8840c2039e` |
| Debian | `077d8af19db4b523405339b8e0266c922307ddc3b8788ccebab9ff5226ca2f39` | `a10919c2262f675e5615d9aa972d5778eba2624809afc70bdb363722f3870595` | `e901ee98f20a2ce57e322e729b7d33d7fc5f7382b2d7690b0f6aec81c22ee949` |

## B280: Invalid environment pair rejected before child startup (A03.02 partial)

Windows x64 and native Debian x64 passed `731ca44bbbc5fcfc8aa10591faf7660b50c307b4`, tree `9954e7085e67a80b2487ec710bf1eabfdc56b3f1`, using frozen `ab9780cb`. Two ordinary invalid configurations returned prelaunch `invalid_spec`; there was no child startup marker or active route and the existing worker kept responding. The same fixture with a valid synthetic pair registered and reported the exact value and PID. The independent pass compares launch/status records, PID marker, SDK result, and three public CLI calls against read-only SQLite; nine source hashes and both frozen artifacts were checked on each host. The first run hit an unsupported wait-helper keyword in the fixture; only the corrected same-source runs count. No static boot or whole-family claim.

| Host | Raw CLI SHA-256 | Rejection and control checkpoint SHA-256 |
|---|---|---|
| Windows | `679626a34bf9e26fe0057ff382261c0353bd1705c4fb584c419787788ce7fafe` | `5f9c6d9851d2196bc38a6c6a3174352f8e34ed9a0b5823a7c26cf6b6c51e3d4a` |
| Debian | `a4747d7b108fe72cb2662ca602b14613f8a6d73afe17e3dd29651e09d59a84d8` | `1d983e7d93aa2664844d24b6a2b193edcc67f15aea3d89a9dd7f49bb16a95730` |

## B281: Offline storage-index maintenance after a writer lock (F05.03 partial)

Windows x64 and native Debian x64 passed `8870d526470b241c134dcc0b00763cd8a31b318b`, tree `427ca1f9c387ac99d09b9641c198b914980b7b30`, on frozen `ab9780cb`. A second SQLite writer independently confirmed the isolated write lock. The documented offline rebuild was refused with DatabaseBusy and left existing rows, registry and target indexes untouched. After lock release, the retry and an unlocked clone produced the same index definitions and public filter results (match, distractor and no match). Independent verification matched three maintenance replies, six public query receipts to their respective read-only SQLite audit and exact field results, seven test-source digests and the two frozen artifacts on each host. The initial fixture assumed the global count was two; maintenance also builds other registered fields. The corrected run uses the physical indexes and compares the reported count with the clean control; no product defect inferred from that fixture error. No kill, mid-write interruption, or whole-family verdict.

| Host | Raw CLI SHA-256 | Checkpoint SHA-256 |
|---|---|---|
| Windows | `661236abfc127d6e4189bf6140f5325e5cb84f1bec97ab644e708712822cf287` | `8ed04a374bf8bf14a5951f1652822fca56f17a8a7af901e1026f93187a545445` |
| Debian | `7744edec2bdce6e5e087ad3d7b8655350c326c6cda56f28531fda469f5c3e693` | `3007d0aa6f0b77b1b0b02a967e27017ea69c3691f3a079026d7341b113824799` |


## B282: Explicit no-timeout Python wait (L06.01 bounded control)

Windows x64 and native Debian x64 passed `e4d70ca0816070ed0246ee86a4aa7f833c58efbd`, tree `3c081851d4018024fa9c3b46a41fbcf7e25f75c8`, on frozen `ab9780cb`. Public Python `wait_result(timeout=None)` was pending while the isolated target was held behind a predeclared 2.75-second gate. Before release, the caller remained alive, SQLite showed started with a single outbox entry and no terminal row. After release the original request completed once, the caller received the genuine receipt and the result slot returned to baseline. An explicit 1.25-second request timeout in the same module remained a local timeout; it did not cancel target execution. Independent verification matched the raw CLI reply against the read-only SQLite ledger, one target entry for that logical case, all 12 unique executions, seven source digests and both frozen artifacts per host. This verifies only the bounded window; neither indefinite wait nor other SDKs were tested.

| Host | SDK wait (s) | Gate and raw CLI SHA-256 | Target execution log SHA-256 |
|---|---:|---|---|
| Windows | 2.794 | `1f02e551ea8b8763952687e5abb7e1b20860114cd9556485fd340c59abbe6c48` | `ac9c484baceee606e35357a2ed6c22068d8db877984ae01295e21b85d3f1dd64` |
| Debian | 2.784 | `bca81db7e1bbba714e6582143cba02889b671484457ddd81336cfb93f6173d67` | `fa6d034cc6365a31c1cebd53a0d67957f765501300b4c036bd08e3f410e9e76d` |

## B283: Concurrent C4 root isolation (A10.01 partial)

Windows x64 and native Debian x64 passed `59ac161e8c243d9a0c7ab347f258b38bad7b43a7`, tree `b874c3f7ede18aa1ac43bafb02ecda58872e65a4`, on frozen `ab9780cb`. Two kernels used the same domain and virtual pathname in separate C4 roots. The second kernel did not find the first kernel's committed file before creating its own; the first retained its original bytes after that independent write. Overwriting the first left the second index and bytes unchanged. Independent verification matched nine public CLI receipts to their read-only SQLite audit and confirmed both physical paths, exact bytes, distinct endpoints, seven source digests and the two frozen artifacts per host. Both initial runs stopped on a test-side tuple unpacking error; the corrected fixture passed. No claim about TCP ports, shared root configurations, or whole-family qualification.

| Host | First CLI SHA-256 | Second CLI SHA-256 | Checkpoint SHA-256 |
|---|---|---|---|
| Windows | `709f0db99620a9593be9cd70429a7d660b43cc2334d54e32fa963f1a735b0906` | `48e436cb108dc7108c4e90c5c135e23b2839214e4e41e10b0944b7ad078d00a2` | `b30d7b1191ac1dfb97d810c60e6c7cd6ef2dc6088b6fd0127af852da63cbad41` |
| Debian | `75b553a40dc4fdc3e81d2c40bb9f73b93799f1b6bafa2f491afa0b39450033c5` | `8c1d7374becceb7461846c6976063b933a3f6a4678c31166f638c7d5a8851f0f` | `d8cebfd2e4e321d24f4cbe35cf93d14fdae313789f539ccd7b580f5327bd8a45` |

## B284: One Windows Job child after abrupt kernel exit (J12.03 partial)

Native Windows x64 passed `d3984871617a85d18657350ff80b2187b63e7564`, tree `84a0ae27237ce1c344d3055f82229e775ff1e6dc`, on frozen `ab9780cb`. The enabled domain Job contained both the domain and its sole child, not the kernel. The fixture held the original Win32 process handles and observed both alive before the isolated owner kill and signaled afterward (11 ms from kill request through observation). No explicit detach or direct child termination occurred. The isolated kernel restarted with zero domains and completed fresh business after attaching a control domain. Independent verification checked both public CLI receipts and their read-only SQLite audit rows, one recovery execution, nine sources, and both frozen artifacts. The initial test import required a dependency absent from the runner; it was removed before the measured run. Windows-specific, no Linux substitution or claim about multiple descendants.

| Raw CLI SHA-256 | Job observation SHA-256 | Restart observation SHA-256 |
|---|---|---|
| `b765e73d46d76d86d10f46b3e31283cc79240c44a27025a45082d0672e8430aa` | `29ad31cf23b8c7dd2a61304bed98131ae8c653f8a56a162f434601b48df04536` | `d80fbd4bead60c9803e5e365f9aa5155cc71faed1caeaaceaa0e1e78a460943c` |

## B285: Link B281 storage records and retry to F06.03 (same execution)

Reopened both B281 native runs rather than repeating the work. Their manifest/result digests, seven source digests and both frozen artifacts per host still match. For F06.03, the failed offline build request was refused by a separately confirmed SQLite write lock before DDL. Original business rows and field registry matched byte-for-byte logical SQL snapshots before rejection, after rejection, and after retry; only the expected expression indexes appeared. After release, the retry and uninterrupted clone had the same physical index definitions and the same three public filter results (positive match, distractor, and no match), independently linked to six CLI/audit receipts per host. The original B281 witness now links these two bounded variants as well as F05.03. No added test run, failure during DDL, storage page-write claim, or whole-family credit.

## B286: Link B236 public discovery to B08.02 (same execution)

Rechecked native Windows x64 and Debian x64 B236 on the frozen candidate, test commit `59e5ae8354f9a361de5d2dab732a3c0f7a4dd27f`, tree `80292379e87c2b6afd3e497c126b2e6e9becfc59`. The matching SDK completes registration before entering the candidate's held startup hook and sends Ready only after it returns. On each platform, the raw SDK discovery responses, through the public business handler directory, had one route and the old instance and legacy request/result schemas while the candidate was held. After release and a real successful new-generation call, the same queries showed only the new instance and current schemas, including while the old call was still draining. Both include-inactive settings agreed. The independent checker correlated 12 discovery receipts per host to read-only SQLite, checked the gate markers and real calls, and verified eight source digests and each frozen binary/wheel pair. Both B08.02 variants use the original B236 witness (no new execution). Does not claim coverage of the registration/call race, failed candidates, other SDKs or the whole family.

| Native host | Raw client trace SHA-256 | Pre-Ready witness SHA-256 |
|---|---|---|
| Windows x64 | `449b1bc508b6514e577f206a4b0886e2011c02767d0e92c7ff6af943aa65e558` | `3d84e19879d7dbb46ca46604038391e7df2191aecf71aec8bd9ef935e333c5d9` |
| Debian x64 | `058943ae0d86c423ec7c78a36ce7f679166e918ad8157b92cfd3381ce481b41c` | `6f342e2b5f612fdc61f1885105709d7ac97912e9be54e2a7618ca0eef057123c` |

## B287: Target-bound contracts in one SDK fan-out (B07.01)

On each native host, one public Durable SDK send to three registered receivers produced three IDs sharing one logical send. A string result and an integer result each matched its own declared schema; the third receiver explicitly declined at the business layer. Independent checking linked the raw public directory contracts, actual handler entries, all 12 SDK receipt stages, the outer CLI result and four terminal read-only SQLite rows, plus seven source and both frozen-artifact digests per host. Exactly one entry per receiver. This does not cover invalid-target/contract admission rejection, sibling-order variation, other delivery policies/SDKs or the whole family.

| Native host | SDK receipt trace SHA-256 | Handler entry trace SHA-256 | CLI trace SHA-256 |
|---|---|---|---|
| Windows x64 | `1a7e93ce5287b81d6ef76429afd866da5a4895f8ea4eec5d8aa5b46dea0c8449` | `cf64f3bfcc5dbd9e9477cf932f5ebbbb2a3eec3d773a0e832b974a094eb1fb76` | `17a807fe3119c3544ee2425d6589220668fb4f0821684002e407cc45a5c7e419` |
| Debian x64 | `b986218047d7d47ef3871a83561efa6d0cad6f70e8f685f663cc15322d23bcb7` | `cb15ab2e370df4ff74cf83baf4ba1a7b2ddea9b884d5371e41e509588b7d6b8b` | `dea3b05ed5b268f3269e906fb5767460b9519dbd1d2bb50e103520b32f91e269` |

## B288: Three supervised children outlive neither the Windows Job nor its owner (J12.03)

On native Windows x64, a public probe confirmed the domain and three direct children belonged to the immediate Job, with the isolated kernel not in that Job. Four separate process handles verified they were alive before the owned kernel was terminated and all signaled 12 ms after termination began. No domain detach or direct termination of any descendant. The same isolated ledger restarted with zero domains; a newly attached bystander handled the recovery call. Independent checking matched both CLI receipts to read-only SQLite, the bystander execution to its ID, ten source digests and the frozen binary/wheel. No deeper-tree, Job opt-out, Linux or whole-family claim.

- Process evidence SHA-256: `512653b6c8591147866c42dd2ae990b2ae54ed85cac917c941756d4917b47801`
- Restart evidence SHA-256: `a59e8ed5827807534db28976b13ab3893a266dee46e931c6a4b8e0018522956b`
- CLI trace SHA-256: `72af03581c35ea4029da7d0ecf376f66bf0ab842890ae39dd17366ea42cfeaea`

## B289: Link B223 raw discovery evidence to full-view exact conjunction (B09.02)

No new execution. In the existing dual-native Python SDK B223 runs, full view with target `provider.incoming` and type `Null` returned exactly that active handler with its complete contract. Changing the type case, specifying a differently cased domain, or combining the target with the separately registered outgoing handler each produced a successful empty result. The frozen source defaults those three queries to full view. The independent check matched all four SDK results per host to CLI and read-only SQLite, checked the active directory controls, and verified the original manifest/result digests, eight source digests and frozen artifacts. Credit only the full-view exact conjunction; no directory-view conjunction, protocol entry, or whole-family verdict.

- Windows raw CLI SHA-256: `ca8ff78d4d2eccfa1628c81c6b9110fcef28160a0f8ba1b33afba8aca06068c9`
- Debian raw CLI SHA-256: `571a1917e258ce9d7e0aa66c5e87801179f639b02d14879818321a486baafad7`

## B290: Refused sibling does not suppress a valid target (B07.02/B07.03)

Native Windows x64 and Debian x64 passed on frozen `ab9780cb`. Four public Durable Python SDK sends each contain one valid recipient plus one absent route or one registered recipient whose declared input requires a field not present in the shared payload. Both target positions are exercised for both refusal causes. Per host, the independent reader matched five outer calls, nine child terminal rows in read-only SQLite, 24 SDK stages, and five actual entries; each refusal had only its own precise terminal result and no processor entry. Each valid sibling executed once with the original marker. A separate valid request executed the strict processor. Directory controls, seven source digests, and both frozen artifacts matched per host. Positions are input order, not an ordering guarantee for receipt arrival. No other SDK/policy or whole-family claim.

| Native host | SDK receipt trace SHA-256 | Handler entry trace SHA-256 | CLI trace SHA-256 |
|---|---|---|---|
| Windows x64 | `4d6dbb653f1af9be16a8f474db2ded402bb7a56b6919a2261a997055623c1a13` | `4187fb2c01d07cf2295c0bda0117a3be45a7bbc880fa27e133615d8bbc19a6f0` | `bd043e473a945f6e39125f03cd59681caa53ce89fd089ff109b47bfff870b525` |
| Debian x64 | `024219d72fca82c5e139c67baac0b9a9089a024af5795074dcaa88787b5158b7` | `99e7a14bf2ab58bc86138b77f456864d6108428b57fb9f2bd16fdbd3b862a2a7` | `3986d3954eaef98e2159190d99667e0677b513fb97faa9bbc2ae80255257fd25` |

## B291: Legal source imports under the static checker (A07.02)

Native Windows x64 and Debian x64 accepted six separate legal source files: public Python, Node and Rust SDK imports and separate NumPy, Zod and serde_json imports. Per host an independent reader verified each raw single-file CLI report returned zero violations, matched the original and retained file digests, and checked three fixture/source digests and both frozen artifacts. Only the static checker ran; no source fixture or third-party dependency was executed or installed. No claim about indirect imports or full-family coverage.

| Native host | Raw CLI SHA-256 | Source before/after digests SHA-256 |
|---|---|---|
| Windows x64 | `25605e1cd8b74dca16c74811f7561fe6295bb4d71fd0c9618d4e0e69ff0464d6` | `c4acdf937f498b5c6cdda28124e626a37f66c33e3fc5401bcfbfe096d43f5b1d` |
| Debian x64 | `dda6c206b4c37078eb81fcf6a247078bc8e0d8f377dd0996e368632c9d905899` | `7ae2c00b9a360ebff722fbb0e5a9a683f5e3c846b08d27f6e0603c4795d89fbb` |

## B292: Calls before and after explicit route changes

- `registration_call_boundaries`: native Windows x64 and Debian x64 on frozen candidate `ab9780cb`; test commit `4d1937a`. Adds the four sequential `B08.01` before/after combinations for registration and unregistration.
- In each run, the target was absent before attach and after detach (full route/contract view empty; explicit call returned `target_invalid`, no handler entry). After attach and before detach, both calls completed against the same registered generation and its public Echo contract. The similarly named peer handler completed at all four checkpoints; there was no accidental peer execution for the absent target.
- Independent readback checked eight CLI receipts and catalog snapshots, six execution records, all eight corresponding SQLite terminal rows, the two frozen artifacts and six test-source hashes per host. This does not cover a call concurrent with attach/detach, a live observer stream, or the full family.

## B293: Log spool recovery after a failed main history insert

- `log_spool_main_insert_retry`: Windows x64 and native Debian x64 both passed on frozen candidate `ab9780cb`; test commit `f91fa1c`. Covers `H03.01` import_write/write_failure and `H03.03` main_abort/retry.
- One ordinary Python SDK log was committed in the isolated spool. The SQLite main-history INSERT failed with the fixture diagnostic, with no matching main row or cursor advance. After removing the scoped fault, the spool drained and the same log appeared exactly once in main history.
- Independent read-only verification reconciled the raw CLI receipt, SQLite audit and final history, cursor, pending row snapshot, kernel diagnostic, seven test sources and two frozen artifacts per host. Not a media fault, crash, flush RPC, or whole-family verdict.

## B294: Normal transient SDK transport spills to temporary SQLite

- `transient_sdk_spill`: native Debian x64 passed on frozen candidate `ab9780cb`, test commit `d6dc90d`. First executable sample for E02: paused Volatile/Ephemeral in E02.01, both observed queue phases in E02.02, and both policies at spill/drain in E02.03.
- Ordinary Python SDK sent 64 distinct 64-KiB-class business messages for each policy while its registered isolated test receiver was stopped. Each run observed an actual 2,191,360-byte unlinked temporary SQLite file in the Kernel's file descriptors, no handler entries yet, no durable business rows, and successful unrelated calls during the pause. All 128 messages then executed once in submission order with matching content and receipts. Post-drain calls succeeded; each temporary file closed when its receiver was retired.
- Independent verification checked Linux identity, six durable control receipts and their audit rows, 128 transient IDs against the durable ledger, sender/receiver/receipt journals, raw pause/retirement snapshots, seven sources and two frozen artifacts. The first OS checkpoint attempt did not inject a pause because the test incorrectly assumed that Kernel and child shared a process group; the successful rerun verified the actual parent PID. No Windows, slow-but-running or fault variant, no replay claim and no whole-family verdict.

## B295: Real capacity exhaustion on the isolated log journal

- Native Debian x64, frozen candidate `ab9780cb`, test commit `4a3648a`. First executable H04 sample: H04.01 `buffer_volume_full`. Invoke this selector under `unshare -m --propagation private python3 controller/lab.py ... --case log_spool_full_volume` with mount capability. It refuses the host mount namespace and exhausts only its own 4 MiB tmpfs; the main ledger is on a distinct device.
- Independent allocation returned ENOSPC with zero free blocks. Kernel diagnosed SQLite disk full and its public QueryRuntime reported that same error. A completed business receipt did not constitute a log persistence receipt: the failed log was absent from both pending spool and main history. The previously readable log remained once, and a new log persisted after space was restored. Runtime health still reported the append failure after the new write succeeded; this is an observation on the frozen candidate, not a current-main or contract verdict.
- The fixture retained raw CLI receipts, main and spool SQLite, and the runtime and volume snapshots. The independent reader checked all six CLI/audit pairs, SQLite integrity, source/artifact digests and mount cleanup. The first run reached both assertions but did not cleanly unmount because a reader remained open; the retained rerun explicitly closed the reader and unmounted successfully. No readonly main, flush timeout, pending replay, or whole-family claim.

## B296: Failed C4 write publishes a zero-byte object (negative evidence)

- Native Debian x64, frozen candidate `ab9780cb`, final test commit `e9fa9f1`. First M04 sample, business-write plus real domain exit on an isolated 4 MiB C4 tmpfs. Run in a private mount namespace with `unshare -m --propagation private python3 controller/lab.py ... --case c4_full_volume_exit`. The main ledger was on a separate device.
- The normal Python SDK's 256 KiB write received `execution_failed` with actual ENOSPC. Despite that receipt, a new zero-byte object appeared in the index and was readable via the SDK. It persisted after the receiving domain exited with code 29 and after space recovery, detach and reattach. The prior object's bytes/ID were unchanged and a new write succeeded after recovery. The test still **FAILS** because a failed write must not publish the new object; it is not entered as a passing witness. No Windows, temporary spill, log buffer combination, or present-day mainline claim.
- The independent reader reconciled eight CLI/audit pairs, old/new PID and exit diagnostic, object IDs/bytes, distinct device and zero space snapshots, seven source digests and both frozen artifacts. Manifest SHA-256: `e11325858cfa9570dbb0fe771e3e128adc8166d353658115e77da98d8de3fa54`. Raw FAIL SHA-256: `aa1b0231e02894f239a4659ecb422e621e3fe0fdec4fc1e2daac09d75ac3a000`.


## B312: A distinct detach did not finish during a gated update (negative evidence)

- Native Windows x64 and Debian x64, frozen candidate ab9780cb, test commit eb7e0fbb4a0834861f464ecb58e8812ffe01abfb. J07.02 tested only one pair: ordinary CLI rolling update of one domain held in SDK startup, plus ordinary CLI detach of another. The first operation was still pending with no release marker, and both original domain processes were alive when the second CLI either failed to connect (Windows) or was still waiting after three seconds (Debian; later connection reset).
- After the gate opened, the update completed, the new generation served a normal durable call, and an explicit fresh detach of the second domain succeeded with route and PID gone. Independent review checked 20 Windows and 16 Debian CLI records, nine source hashes per host, both frozen artifacts, the gate, native PID records and SQLite. These are failures against the tested CLI overlap expectation, not a passing witness for J07.02. No finding here about the SDK control path, the precise code responsible, other operation pairs, or latest main.
- Windows manifest/result SHA-256: 702336a5bcda83207ea32b34caa6d6a1012d3a1b973b7fb586b834587fdbe185 / 744e8cbfa0921bb6c77183c7df653789e7883725878f61e562bff5492f103661. Debian: 963c35864d1aa570383d2c65fe25776aa0d2a673c630191dd012868fec7da08a / 0c8aa8e4c1492954242a9bf28bdfb783ab6fef09f3433c3c5f94b84f273ace8a.

## B313：同一虚拟路径的第三个独立归属，G08.03

冻结内核 `ab9780cb` 和配对 Python SDK，原生 Windows x64 / Debian x64。三个域均写入 `shared.bin`，各自字节不同。接收方先后读第一来源、第三方独立来源、第一来源的正常 SDK 引用，每次同时读取自己同名对象。三个目标回执与 SQLite 终态逐条一致，三个物理对象的 ID、路径及内容在每次调用后均不变。独立脚本另核对 9 条业务终态、7 份源码及冻结制品。只新增 `independent_owner_if_applicable`，不计 IPC 字节量、其他 SDK 或整族。

测试提交 `990d0a117f40ac9a3c6a00d1fcd870ecbb06551b`，tree `87c6cc356b1e5ac74a9c2add582127c22c7f0a3c`。

| 平台 | manifest SHA-256 | results SHA-256 |
|---|---|---|
| Windows x64 | `cd9ab569945ea945989f6a207a4c4ae6638771b313fb79b08d1dd8464771a14b` | `d6771d37d955b984fb8c4c63c05453000874391b6431c723227546970622eb2d` |
| Debian x64 | `099249182e44eff33c780d24b73315219228c7d24e93d0acb5051bd0c3d7d662` | `92ef97999c26a4ca0d06ea6ebe21740e583347caf94db36b84d7363d43644491` |

## B314: File-backed update rejects an unreadable configuration path

- Native Windows x64 and Debian x64 PASS on frozen ab9780cb for J05.02 file=unreadable only. The config path continued to exist but was a directory, independently shown unreadable as a file. An ordinary Python SDK update returned an explicit boot-config read error and rolled_back, not a parse rejection or a fallback to the previous spec. The old active instance ID and ordinary call generation stayed unchanged; a subsequent valid file yielded a new active instance and a successful call.
- The independent verifier reconciled 24 Windows and 14 Debian CLI records (10 and 9 completed CLI/audit pairs), three execution records per host, native error codes, eight pinned source hashes and both frozen artifacts. This is not an ACL, device failure, or entire-family result.
- Tested commit cdd4eb2d9c4fde8b1d8d1357a9a785e219092bbe, tree a04afcca77a1b5c0990a803f32605c2f0683d981. Manifest/results SHA-256: Windows a6aff3afd188d84c94d9535dd8c8c8673bdcc90911c980ac75091cee407c9d48 / d7ffd82c9fcd7a5a1cb682b08cb85716a30dfb7b0e53943fe6ee3677acfd4ebc; Debian 0ed40c2ba8679a833bb7692ac9fec7546008e1df4a967d0d76951eb368a848d4 / 1791ab27c93527c6aecacf81de9cb8a80d2f2f1de6e7c8aee32fd6ee0c9bb8e4.

## B315: Notify after explicit subscriber disconnection (H13.04)

- Reused B260 native Windows x64 and Debian x64 evidence from frozen ab9780cb, no product rerun. The control listing and PID checkpoint confirm the original subscriber stopped before the test Notify. The send was acknowledged as delivered and independently audited in SQLite, but there was no subscriber callback. The reattached subscriber with a different PID received a new notification, not a replay of the missed one.
- Independently rechecked seven original source digests against the tested Git blobs, both frozen artifacts per operating system, ordered detach/reattach results, seven CLI receipts per host against SQLite, three notification audit entries and the four actual stream callbacks. The first Debian run reset the control connection before reaching the oracle and is not credited; the successful same-source repeat is recorded in B260.
- H13.04 subscribers=disconnected only, via explicit subscriber detach. No claim of unexpected connection loss, slow subscriber, telemetry replay, default severity or whole-family qualification.
- Tested commit 55ad70e0ba6fa291824b22974a0e7e1f3c31b0f8, tree ffae91a4a6b06738c80aad62cbbf9e83089b46ce. Manifest/results SHA-256: Windows 929133936c5f0e6cb4ee8877f76ad79276acfd0c76de6175dd6afa3f79f0e96c / 12bae8fd8c55c9dc3ce19657f15778375be748c5a547850928f680bc4b0e417d; Debian 72589bae6e9361c4e5e0d0d2e846eb5cc016b181d7a36bcff55e3b9d7edbd4c2 / f7014adda1fb01fed34bd08423c11104c78784015ad7c880e8694380273a3f3e. Original raw CLI, PID snapshot and callback digests are in B260.

## B316: Node SDK automatic C4 resolution (G08.04)

- Reused B309 native Windows x64 and Debian x64 records for frozen ab9780cb without rerunning the product. The frozen SDK contract distinguishes Python/Node automatic C4 handling from the Rust explicit path. On the pinned Node SDK, the handler dispatcher decodes nested references before invoking the processor. The receiver consumed the resulting handle directly, with no explicit lookup or conversion on the received value. The SQLite delivery contained only the reference; the receiver read the sender's exact 1 MiB and independently read its different same-name local object.
- Rechecked 10 historical Git blobs, the actual SDK sources and frozen artifacts, 24 Windows/19 Debian CLI records, four terminal audit rows per host and the physical bytes. Reuses the original B309 run fingerprints under the same witness. G08.04 resolution=node_auto only; this adds no Python-auto, Rust-explicit, reverse direction or whole-family evidence.
- Tested commit fb0ba3c46fed434a809ec6405d1a845f6c416638, tree 54081b12daf4ad817c7edaed0ce11f62d1466f84. Windows and Debian manifest/results fingerprints remain in the original B309 witness.

## B317: Native Python C4 normalization of extra leading separators

- Windows x64 and Debian x64 PASS on the frozen candidate ab9780cb for G04.01 path=normalizable (extra leading separators only). Writing with the alternate spelling and reading with both spellings produced identical bytes. Canonical get/list, one SQLite index row, and one flat physical file agreed.
- Independent verification matched 16 Windows and 11 Debian CLI records, the durable receipt on each host, seven pinned sources and both frozen artifacts per host. The first two fixture runs did not count: they attempted unsupported interior separator normalization, then attempted to read the internal object ID from the public view. This does not qualify other spellings, other SDKs, or the whole family.
- Tested commit a9407f1b86c9979f1bc6cbbf90e637a1e355e376, tree ca607e79f4b70ad370600df80c9b6b9796239140. Fingerprints are in the B317 variant witness.

## B318: One native QueryLogs request over a fixed history

- Windows x64 and Debian x64 PASS on frozen ab9780cb for H09.01 other_documented_read × one. After 2,003 ordinary logs committed, a single SDK QueryLogs request returned the newest 2,000 IDs and the correct continuation cursor. The independently read SQLite history remained unchanged and the two CLI business calls matched durable audit.
- Independently rechecked 11 Windows/8 Debian CLI records, seven pinned sources and both frozen artifacts per host. A new isolated run on each host supplied the single-query control, not a query taken from a repeated-query run. No latency claim, other SDK or family qualification.
- Tested commit 315726b3f3fa8cecdd5bbe34844d346b9f985fcb, tree 6bae7682493a1b04c0cd6ef2e8dd1848ab323dc5. Fingerprints are in the B318 variant witness.

## B319: Native control replies are not business receipts

- Windows x64 and Debian x64 PASS on frozen ab9780cb for K07.04: successful ping, list and detach use native control replies without business stage or message identifiers and add no durable business audit rows. List confirms worker1 was detached; worker0 completes the three distinct business calls once each.
- Independent readback covered 24 Windows and 19 Debian CLI records, five explicit control replies, three durable business receipts per host, six pinned sources and both frozen artifacts per host. This covers valid private control and local business calls only, not TCP, handshake errors, concurrency, or the entire family.
- Tested commit 10181ea9941f5fa95e94823634d75c470745a081, tree a3f66774b81a795988f03987ce6a20d8e29791e1. Fingerprints are in the B319 variant witness.

## B320: Sequential Start on an already active domain (contract gap)

- Windows x64 and Debian x64 both reproduced the same frozen ab9780cb behavior through the public Python SDK: each explicit Start using the saved spec completed successfully, ended the previous target process, and published a new PID and handler instance. The peer retained its PID, route and successful calls. The fixture passed; the J01.03 repeat_start variant is **not credited** because its oracle requires documented idempotence or conflict and the examined Start contract does not say whether an already-active target is replaced. No concurrency or current-mainline claim.
- Independent check: 58 Windows / 38 Debian CLI records, seven public call receipts matched the SQLite audit per host; three target calls and two peer calls matched their separate execution logs. Eight pinned sources and both frozen artifacts matched on each host. The first run failed only because the fixture combined the two execution logs and compared them to the target-only list; the corrected runs counted both separately.
- Tested commit `4de5d652f0379b42ea5ad036739fc6f973fb0d49`, tree `3bc1d0859df8b6cff07cee53c3a5a28ffea27b86`. Raw manifest and results SHA-256: Windows `70ee523fdfd76e5c895706a933864df47012e47e80f2c835f38fe45bb481655e`, `ca130880c2c53e16f39c41013b885ae604c364b42509f9f48406bfc473bf69a5`; Debian `01a9be6270e0b7c59a5b67c06c37a8155562d2faf7cb127f330cb9f259b42d66`, `f68da39a760a75951834cb1b85ea8203b4c373be9989788229de82e35c0d2533`.

## B321: Single native QueryObserver and QueryRuntime reads

- Windows x64 and Debian x64 PASS on frozen ab9780cb for H09.01 (one of each operation). Of 280 completed business calls per host, the one queried ID returned its four stages in order. The single runtime read agreed with independent control listing and handler directory on the target PID, ready route and instance. The two inner read IDs left no durable audit, live message or outbox entries.
- Independent readback covered 41 Windows and 26 Debian CLI records, 280 recorded executions and their read-only SQLite audit records per host, eight pinned sources and both frozen artifacts. This is not repeated-read stability, size or throughput evidence, nor a full family pass.
- Tested commit c0833e38003afa7412edb38e894ade6eea7534e1, tree f3cab79909b068b560a4217dfc6ebf03a07de554. Fingerprints are in the B321 variant witness.

## B322: Opaque SDK endpoint identities across live peers and replacement

- A05.04 `concurrent_distinct` and `successive_generations`; native Windows and Debian x64, frozen candidate `ab9780cb`. Two ordinary Python SDK domains were active together; one was replaced through the normal rolling update while its peer stayed active. The legitimate fixture reports run-keyed labels of its own assigned ingress and egress, not actual addresses or credentials. The disposable labeling key is deleted, not exported.
- All six directional labels across the old generation, the replacement and the unaffected peer were distinct. The peer kept the same labels, PID and instance ID. Each of the four SDK-handler receipts was reconciled with the separate control list, handler discovery and read-only SQLite audit. Both manifests matched seven source files and the frozen kernel and wheel. Initial fixture runs used an unsupported `--json` flag with `control list`, not a product failure; the corrected native runs are the witnesses.
- No raw wire traffic, connection to an old endpoint, host restart, duplicate attach, other SDK, or whole-family credit. Windows: 43 retained CLI records. Debian: 32. This comparison does not imply a protocol security verdict.


## B323 - Request-to-generation binding across cutover (J04.03; B258 evidence reused)

Native Windows and Debian x64 on frozen ab9780cb: an old request entered before update and remained in flight through cutover; three other gated precutover calls ran only on old, and the first successful postcutover call ran only on new before releasing the old request. Bound generation is established by public directory instance IDs and generation-marked fixture executions; the terminal receipt exposes the logical target, not the instance ID. On each host the logical target and original message ID agree with exactly one terminal SQLite row and one fixture effect. Rechecked 39/37 raw CLI records, 12 public directory snapshots and five executions per host, eight original sources and both frozen artifacts. Used the existing B258 test tree and run fingerprints without rerunning or duplicating evidence. No whole-family or general transport-failure claim.

### B324: H04.02 restored spool media, existing B295 witness

Native Debian only; reused the original B295 run, no new injection or duplicate fingerprint. A successful normal SDK emit was independently followed by one readable baseline row in main history. The same ID and body remained alone while the private journal volume was full, then survived exactly once alongside a newly persisted row after freeing blocks. The retained spool contained none of the fixture records. Six CLI results matched the read-only audit, and the original run fingerprint, seven source blobs and both frozen artifacts revalidated. The rejected full-volume log was never admitted; this does not demonstrate replay of pending logs, Windows behavior, or whole-family acceptance.

## B325: Public directory intersections and full business scope

- B09.02 directory `exact_and` and `message_type`, full `scope`: Windows and Debian x64, frozen `ab9780cb`. Seven actual SDK listings across four independently declared business routes. Matched route ordering and shapes, a conflicting domain and case mismatch returned no rows, and full business scope retained contracts without builtin routes.
- Separate positive call executed exactly once; the listing itself executed no examples. Independently checked 31/25 native CLI records, eight terminal audit rows per host, nine tested source files and both frozen artifacts. First Windows attempt used a fixture role that does not register the requested handler; corrected native runs are the evidence.
- No inactive projection, raw protocol, other SDK or whole-family credit.

### B326: Full SDK discovery inactive option, reused B298 runs

Rechecked the original Windows x64 and Debian x64 frozen ab9780cb runs without restarting the product. Each native host has four SDK query pairs with identical full-business/exact-target parameters except for `include_inactive=false/true`: before candidate startup, while the candidate's startup gate is held, after rejection, and after a healthy takeover. Each pair is identical and exposes one active route with its full contract; during and after rejection it remains the old contract, while the positive control exposes the replacement contract. The eight raw SDK replies per host match their four retained directory pairs. The separate live Observer and actual handler calls, executions, and read-only SQLite audit verify that the visible old and replacement generations served the expected calls.

Checked 47 Windows and 40 Debian CLI records, ten frozen test source hashes per host, and the original Kernel and Python wheel. Tested source a682b246d61191d940c2343dff0a09aa67c65252 / cd096a92ea282658ae6d427bf7dd80dc8c31a88f. Added only B09.02 `view=full, filters=inactive` to the original B298 witness, preserving its existing fingerprints. This is the documented inactive-option comparison around a candidate that never became active, not a claim about discovery of retained historical inactive routes or the whole family.

## B327: Omitted Notify severity

H13.02 `notice=default_severity`, native Windows and Debian x64, frozen ab9780cb. The producer sent the same synthetic payload twice through the Python SDK. The first submission omitted severity but kept an unrelated param; the callback reported info without adding a severity param or changing nested detail. The explicit warning control over the same payload returned warning. Two actual delivery replies, two callback records, two SQLite NOTIFY rows, and two outer business receipts were independently reconciled per host. Readback matched 9/8 CLI records, eight source files and the two frozen artifacts on each host. The initial Windows run tried calling before the publisher registered; it is not witness evidence. This does not establish behavior of other SDKs, a no-subscriber case or whole-family acceptance.

## B328: Database owner after orderly Windows host exit

A09.03 `termination=process_exit, contender=after_release`, Windows x64 only, frozen ab9780cb. A second host holding no lock was explicitly rejected while the owner served business calls. The documented Windows host shutdown event produced exit code 0; a fresh host then owned the same database and served another durable call. Independent readback reconciled 18 CLI records, the two handler executions and stored receipts, eight source hashes and both frozen artifacts. A Debian reconnaissance run exited on SIGTERM rather than taking an orderly shutdown path; the frozen source has no corresponding Unix shutdown handler. It is not evidence of a Linux orderly exit or a failed database-lock release. The prior separately verified forced-exit cases are unchanged. No whole-family acceptance.

## B329: Observer returns to the idle baseline

J14.02 `observation=idle_after_rounds, resource=observer_entries`, native Windows and Debian x64, frozen ab9780cb. In one real observer stream per host, eight attach/update/detach cycles (four successful and four rejected updates) returned the complete domain/generation/status projection to the initial idle baseline. The detached worker was absent, the other entries remained unchanged, and the original sentinel still answered. Independent readback checked 37 observer frames per host, 125/88 CLI records and each host's 18 business receipts against handler executions and read-only SQLite, plus nine test source hashes and both frozen artifacts. The first two attempts fixed fixture assertions about the internal invoke entry and ordering of separate handler log files; only the final runs are indexed. This does not cover observer history, listeners, resource trends, the 1,000-cycle workload, or whole-family acceptance.

## B330: Checker reports one missing domain-table column

A08.02 `schema=missing_expected_column, entry=check`, native Windows and Debian x64, frozen ab9780cb. On each host the clean copy passed. The offline checker rejected a disposable copy missing only `store_worker0.data` and reported the exact expected and found columns. Read-only SQLite independently matched the column lists, saved business record, terminal receipt and complete logical dumps before and after checking. Raw readback covered 13 Windows and 9 Debian CLI records, six source hashes and both frozen artifacts. No normal boot, repair, other missing column or whole-family acceptance is claimed.

## B331: Unchanged continuation against an independent database (B308 evidence reused)

Added F09.02 `change=independent_db` to the original B308 witness; no rerun or separate run fingerprint. On native Windows and Debian x64, the exact original Python SDK continuation returned `contract_invalid / invalid_storage_query` with no partial rows or next cursor on a separately created database with identical business rows. The same continuation worked on the original and its complete backup; the independent database served both pages using its own continuation. Rechecked 44/32 CLI records, 14 current outer audit receipts and six SDK query receipts per host, seven original Git blobs and both frozen artifacts. This does not cover another domain, modified cursors, or the entire F09 family.

## B332: Notify subscription across voluntary Python SDK exit

H07.04 `termination=sdk_exit`, before and after, native Windows and Debian x64 on frozen ab9780cb. Two real subscribers received the first notification. The subject then invoked its own SDK shutdown, returned from the SDK, exited, and disappeared from handler discovery without administrative detach. A second notification still reached the peer on its original route, and the subject callback file did not change. Independently reconciled 38/23 CLI records, eight source hashes and both frozen artifacts, two notification audit rows, two durable call receipts and three callbacks per host. Python Notify only; does not describe internal subscription records, other streams, reconnect or whole-family acceptance.

## B333: Three distinct children of one logical send (B287 evidence reused)

Added C02.02 `targets=two_or_more, logical_submission=one` to the original B287 witness. On native Windows and Debian x64 with frozen ab9780cb, one ordinary Python SDK send to three active targets yielded three distinct child IDs with the same nonempty logical ID and positive sequence. For each host, all 12 SDK phases, three actual handler entries and three child audit rows plus the one initiating call matched. Both original run fingerprints, seven original Git source blobs and both frozen artifact digests were rechecked. No rerun, repeat-target check, routing rejection, policy matrix or whole-family acceptance.

## B334: Restore an unreadable C4 object without replacing it

G06.02 fault=permission_denied, failed/recovered on native Debian x64, frozen ab9780cb. Run this case as an unprivileged user with an owned lab output directory. The actual filesystem returned EACCES after mode 000 on one fixture file. Its Python SDK handler returned execution_failed / handler_exception with permission denial; the adjacent object remained readable. Restoring the original mode restored identical content under the original index entry; all three files and index entries were reconciled. Independently verified 15 CLI calls or commands, four durable inspection receipts, seven source hashes and both frozen artifacts. No Windows ACL, write-path fault, or whole-family acceptance.

## B335: Reuse B290 for per-child fan-out admission (C02.03)

The original native Windows x64 and Debian x64 runs of B290 also witness C02.03. Each host used four ordinary Durable Python SDK sends, pairing a valid sibling with an absent route or an incompatible input contract in both target positions. The per-child terminal results, nine unique child IDs, five actual handler entries, and their read-only SQLite audit records matched. The valid sibling always ran once; refused children never entered a handler. All seven source hashes match the original Git tree. This is one reuse of the existing run pair, not a rerun or evidence for duplicate targets, receipt-arrival order, another SDK or delivery policy, or whole-family qualification.

## B336: Storage visibility while a real delivery is Started (C01.03)

On both native Windows x64 and Debian x64 with the frozen `ab9780cb` kernel and matching Python wheel, the normal SDK sender submitted one ordinary request per policy. Each target entered the handler and the source observed Started. Before the fixture gate was opened, a read-only SQLite snapshot found a Started message and one outbox row only for Durable. Volatile and Ephemeral had neither; no policy had a terminal audit row or a recorded effect yet. After release, each handler executed once and returned Completed. Final read-only SQLite contained only the Durable child terminal; all three outer controls and 12 SDK receipt stages per host matched. Both binaries, both wheels, eight source blobs and the per-run native records were independently checked. This adds the inflight variant without replacing B272's separate post-terminal witness.

| Native host | Durable Started checkpoint SHA-256 | Volatile Started checkpoint SHA-256 | Ephemeral Started checkpoint SHA-256 |
|---|---|---|---|
| Windows x64 | `2b78a92554ff3fe566d71cc65ac87bdc660e83cc626110b9b2b381a01ef5290a` | `94250433f9475f61481f40dc462a6c07620918519d9975a3f364dcf68b25791b` | `9233a627ee001a789ea95e11ed0dfbeca737476836e4d2815a46506450712000` |
| Debian x64 | `84ee5d7d67e322439fcf1fd80f7e15ba4ed39708fb6a8fba4ae4a3ea3b890979` | `df8199217e0940c6564b0c892b807e47efe98fb413475866c07e16cc2f4f98c6` | `905cfe61e138ecd79cd3c09edd2870273ae62f2a039c68b3031c4785e6dba093` |

### B337：注册批次上限的原生边界

冻结候选 `ab9780cb`，Windows x64 与原生 Debian x64，测试树 `55aa0da4bd28d2f25cf9377bea5652a7e0757543`。每端 15 个公开 Python SDK 样本：处理器数 128、消息类型数 32、处理器名和消息类型名各 128 UTF-8 字节、批次紧凑 JSON 1 MiB，分别测下界相邻值、上限和超一。上限可接受，五个超限请求明确拒绝且旧处理器目录不变。

独立核对两端 125 / 106 条 CLI 记录、各 15 条外层 SQLite 终态、五份测试源与冻结制品；运行指纹见见证索引。覆盖 B03.01 与 B03.02 有旧路由的变体；未验证无旧路由、其他 SDK 或整族。

## B338: Online storage queries at a full pending ordering registry (F12.01)

On native Windows x64 and Debian x64 with the frozen ab9780cb binary and matching Python wheel, each host ran 111 ordinary SDK page queries. The physical pending registry progressed from 63 to 64 unique keys, then stayed identical through 32 requests for the same 65th key. Queries against the known ordering returned the same two records in SQLite order. The isolated console recorded one matching warning; this does not establish structured observer diagnostics (F12.02). Independently reconciled 20/17 CLI records, 11 persistent outer receipts per host, seven test sources and both frozen artifacts. Online capacity is covered; promotion remains separate B228 evidence. No whole-family acceptance.

## B339: Confirmed SQLite data survives abrupt process exit (M09.03)

On native Windows x64 and Debian x64 with frozen ab9780cb and the matching Python wheel, one ordinary durable SDK operation stored a business row and received a Completed receipt. An independent read verified both committed records and the WAL mode. After TerminateProcess on Windows or SIGKILL on Debian, a new process reopened the same database file; its read returned the original business row and a new write succeeded. The existing receipt and row stayed byte-identical, the earlier operation did not execute twice, and SQLite integrity_check returned ok. Reconciled 16/14 raw CLI records, three business calls and eight tested source files per host, plus the frozen artifacts. This is process-exit evidence only; no controlled VM power cut, measured filesystem cache mode, C4 durability or whole-family acceptance is claimed.

## B340: SDK endpoint retirement after a supervised domain restart (A05.01)

Frozen ab9780cb on native Windows x64 and Debian x64. A normal authorized SDK
restart ended the original test domain and retired both old transport objects.
Windows checked their absence with WaitNamedPipe; Debian checked the native
socket table, not merely whether filesystem names were unlinked. The fresh
registered instance used two different opaque endpoint labels and completed
the original business operation. Three durable receipts matched SQLite;
32 Windows and 29 Debian CLI records and nine source blobs per run were
reconciled. No kernel restart, stale-credential scenario or whole-family pass.

## B341: Local Python wait cancellation does not resend (L02.02)

Frozen ab9780cb on native Windows x64 and Debian x64. The source used the
ordinary Python SDK to send once, waited on the known ID, and cancelled only
its local wait while the target was held at an execution gate. At that point
SQLite showed Started, one outbox entry and no terminal; the SDK had emitted
no terminal callback. On release, both the SDK callback and the independent
SQLite audit recorded Completed for the same ID and the target executed once.
A transparent counter on the source's real native transport counted exactly
one successful business Send write through completion; it neither changed
nor retained frame contents. Independently reconciled 19/11 CLI records,
two persistent receipts per host, ten source blobs and both frozen artifacts.
No reconnect, other SDK, or whole-family result is claimed.

## B342: Ordinary Python-to-Rust explicit file resolution (G08.04)

Frozen ab9780cb, native Windows x64 and Debian x64: both PASS. The normal Python SDK sends its 1 MiB VFS file handle to a Rust domain, which invokes the frozen SDK's open_file_reference on the incoming value and compares all bytes against the fixture. A separate receiver-owned 18-byte object with the same name remains unchanged. Read-only SQLite independently identifies both physical fixture objects, two preparation results, the child completion, and the outer completion. Reconciled 16/17 original CLI records, eight case source blobs, four pinned Rust SDK sources, and both frozen artifacts per platform. The test does not use direct file paths as the receiving API, and does not establish the reverse direction, transport byte count, other languages or entire-family qualification.

## B343: Active progress retained before its corresponding terminals (H06.03)

Retrospective review of B247's unchanged original native Windows and Debian x64 frozen-candidate evidence; no rerun. For completed, failed and cancelled outcomes, the original live running record equals every intervening retained active snapshot (1, 2 and 4 snapshots respectively on each host). The subsequent terminal has the announced fraction, done and cleared waiting, and its owner's record is absent from the first following snapshot. Independently checked 57/52 original CLI records, corresponding business audit, six original source blobs, both frozen artifacts, and original evidence hashes. The three active-stage tuples mean running before a subsequent terminal, not a terminal state held active; no new invalid-input execution, other-generation inference or whole-family qualification.

## B344: Documented notification history and realtime delivery (H08.04)

Retrospective verification of the existing B270 frozen-candidate Windows and native Debian x64 evidence, with its original witness fingerprint unchanged. Each native run contains exactly seven outer publisher.fire completed calls with matching entire SQLite business audit IDs, targets and results; two observed Notify callbacks and exactly three persisted NOTIFY log rows (including one notification while the listener was detached); and two live telemetry samples with no corresponding persisted telemetry log rows. No extra business audit rows. Checked 37/30 original CLI records, seven original source hashes matched to the tested tree and retained native source, both frozen artifacts, original manifest/result fingerprints, separate event records and read-only SQLite integrity. Credit only the notify_audit_if_documented/persisted_vs_realtime tuple, not a general observer history, overload, dropped-event quantification or whole-family qualification. No new run.

## B345: Repeated sampling after overlapping ordinary calls (H12.04)

Frozen ab9780cb, native Windows x64 and Debian x64: PASS for the concurrent tuple. Two pairs of ordinary calls to two test workers overlap for 26.24/26.37 ms on Windows and 34.01/41.10 ms on Debian, with a separate completed checkpoint after each pair. Each checkpoint interval has exactly three independently executed durable calls, both sent and terminal counters increase by three, and observed drop counts remain unchanged. Independently reconciled 14 CLI records per host, seven exact business audit results plus one ordinary subscription audit, eight source hashes (Windows working CRLF bytes equivalent to committed LF; Debian LF exact), both pinned artifacts, and manifest/result digests. No requirement of instantaneous atomic metrics, no overload, loss, throughput, other SDK or whole-family qualification.

## B346: Ordinary Node-to-Python file handle (G08.01)

Frozen ab9780cb, native Windows x64 and Debian x64: PASS for Node to Python. A normal Node SDK VFS handle is passed in a nested file field, and Python consumes the received SDK file object, reading the original owner and virtual path and calculating the digest of 1 MiB of known synthetic data. An independent receiver-owned 20-byte file sharing the same virtual name remains separate. Both physical fixture files match their expected bytes and digests. Independently reconciled 23/21 CLI entries, four full business audit results per host, actual Python receiver record, ten case sources (line-ending normalization only), four pinned Node SDK files and the two frozen artifacts. This records application-level file-object interoperability and does not assert physical metadata volume, other SDK pairings or whole-family qualification.

## B347: Ordinary SDK request across three delivery policies (C01.01)

Frozen ab9780cb, native Windows x64 and Debian x64: PASS for successful public Python SDK request with Durable, Volatile and Ephemeral. Each actual request return agrees exactly with its four callback phases and distinct target execution identity, bound logical ID, positive sequence, target and terminal payload. Only Durable has a child persistent audit row; all three outer requests have their expected durable rows. Independently reconciled 24/17 CLI records, 12 child stage events, three independent execution records, four full SQLite business audit results, seven source hashes and both frozen artifacts per host. No claim about failures, other SDKs, concurrency, cancel, loss or whole-family qualification.

## B348: Same-policy multi-target identity and persistence (C02.04)

Retrospective verification of the unchanged B110 native Windows and Debian x64 frozen-candidate evidence. Each of three ordinary single Python SDK fan-outs (Durable, Volatile, Ephemeral) has exactly two distinct child IDs sharing one logical ID and sequence, with one successful target and one normal business rejection. All 24 observed stages, six independent handler entries, three business effects, and five complete durable audit results per host reconcile exactly; both Durable child results persist, none of the Volatile/Ephemeral children persist, and no child remains live or in the outbox. Checked 24/25 original CLI entries, eight original Git source blobs and retained native Linux source, original pinned artifacts (including B110 Linux SDK wheel), and the original manifest/result fingerprints. The existing B110 witness is amended without duplicate fingerprints. No new run, mixed policy within one fan-out, duplicate targets, scale, or whole-family qualification.

## B349: Python-to-Rust ordinary file-reference pair (G08.01)

Retrospective indexing of the original B342 native Windows and Debian x64 frozen ab9780cb PASS. The sender uses a real VFS file handle, not inline bytes. The receiver opens the actual incoming marker through the pinned Rust SDK and returns the unchanged owner/path, compares all 1 MiB of referenced data byte-for-byte, and preserves its separate 18-byte same-name object. Original source and both evidence fingerprints were checked again against the original tested commit; original native receipts, read-only child audit and both fixture files match. This establishes the ordinary application-level Python-to-Rust pair (exact byte equality rather than a separately returned digest), not transport byte counts or any other pair. The original B342 witness is extended, not duplicated; no rerun.

## B350: Ordinary successful cross-SDK normalized fields (L01.03)

Retrospective verification of the unchanged B109 frozen ab9780cb Windows and Debian x64 original evidence. Each host has all nine Python/Node/Rust issuer-receiver combinations across its two retained cases. Each distinct child message ID matches the actual SDK sent ID, returned ID, target-entry ID and independent durable audit record; all return Completed, exact typed nested JSON including null, false, zero and Unicode, and exactly one matching entry and effect. Both child and outer full audit payloads reconcile for all 18 audit rows per host. Independently checked 62/65 CLI records, 11 case source blobs (including retained Linux sources), original frozen binaries/wheels, Node entry and Rust fixture binary/lock hashes, plus original manifest/results fingerprints. The Rust source fixture explicitly projects only the message ID, target, status and data into its outer receipt. Logical IDs are retained in six Python/Node-issued child replies only; no logical-ID coverage claim across all SDKs, no failure, non-Durable or whole-family qualification. B109 witness amended in place without duplicated fingerprints or rerun.

## B351: Genuine storage continuation positive control (F09.01)

Retrospective indexing of the original B308 frozen ab9780cb native Windows and Debian x64 evidence. Each source and independent database uses its own ordinary public first-page cursor unchanged with identical query arguments; both yield exactly a,b then c,d with the correct category/ranks, two items each, and a terminal page without another cursor. Read-only stored rows agree exactly with the concatenated results, and the four distinct SDK query replies per host match the original CLI inputs, full CLI outer receipts and persisted outer audit payloads. Rechecked seven original source hashes, both frozen artifacts and original manifest/results fingerprints. Only the positive valid-control variant is newly credited; no negative token manipulation, rerun or new product behavior, and no whole-family qualification. Original B308 witness amended, fingerprints unchanged.

## B352: Ordinary Node-to-Node file-object pair (G08.01)

Frozen ab9780cb native Windows x64 and Debian x64: PASS. Two independent Node SDK domains use only ordinary file-handle APIs; a 1 MiB known synthetic source file arrives as a nested file object and the receiver reads it with original owner/path and matching length and SHA-256. Its separate same-name 18-byte object remains independent. Independently reconciled 14/17 CLI records, four full audit results per host, two actual physical fixture files, receiver record, nine case source hashes, four pinned Node SDK files, and both frozen artifacts. No physical transport-volume measurement, other pairing or whole-family qualification.

## B353: Node SDK registration and ordinary typed dispatch (B01.01, B01.04)

Frozen ab9780cb native Windows x64 and Debian x64: PASS. Two independent Node domains register one and two handlers; exact full public discovery lists each declared message type and schema. Four ordinary legal typed calls have one real handler entry each, exact results and matching SQLite audit. Independent verification reconciled 17/20 CLI records, four audits per host, eight source hashes, four pinned Node SDK files and both frozen artifacts. Does not credit negative routing, other SDKs or a whole family.

## B354: Ordinary Node-to-Rust file reference (G08.01)

Frozen ab9780cb native Windows x64 and Debian x64: PASS. Ordinary Node SDK VFS handle reaches the unchanged B342 Rust fixture, which explicitly resolves the received original owner/path and compares every byte of the 1 MiB fixture. Its separate same-name 18-byte object stays independent. Verified 13/14 CLI records, four full audit results per host, two independent physical files, ten source hashes, four pinned Node SDK files and exact retained Rust binary fingerprints. No separate returned digest, physical transport-volume claim, other direction or family qualification.

## B355: Rust SDK registration and ordinary typed dispatch (B01.01, B01.04)

Frozen ab9780cb native Windows x64 and Debian x64: PASS. Two ordinary Rust SDK domains register one and two handlers. Exact full public catalogs include all declared types and schemas; four legal typed calls have distinct real entries, exact returned data, and matching persisted audit. Independent verification reconciled 14/15 CLI records, four audits per host, seven test source hashes, four frozen Rust SDK files, identical retained Cargo.lock fingerprint and actual fixture binary digests. Initial Debian shell interpolation error occurred before the controller started (not a product result). No negative routing, other SDKs or whole-family qualification.

## B356: Rust-origin ordinary file reference across all SDKs (G08.01)

Frozen ab9780cb native Windows x64 and Debian x64: PASS for Rust to Python, Node and Rust. The source creates its own ordinary VFS object and uses the documented SDK file_reference API. Python and Node return exact owner/path and matching 1 MiB digest; Rust explicitly compares every byte to the known fixture and retains original reference. All three distinct same-name local controls stay independent. 28/29 CLI records, eight full audits per host, four physical files, two independent receiver records, twelve case sources, four Node and four Rust SDK sources/manifest, matching lock and actual Rust binaries independently verified. Together with prior recorded ordinary pairs all nine G08.01 combinations now have dual-native positive evidence; this is not G08 whole-family qualification or transport-volume evidence.

## B357: Valid existing schema and history normal boot (A08.01, A08.03)

Frozen ab9780cb native Windows x64 and Debian x64: PASS. Two genuine terminal audit outcomes and one stored business row exist before detach and fresh normal control-plane startup. The complete 25-entry schema and tracked history are identical before/after startup; ping succeeds, domain list initially empty, fresh worker reads the original record and commits another. Five full audited returns, two independent entries, 20/19 CLI records, six test source hashes and two frozen artifacts verified. Not a full historical scan, config-entry proof, physical database-byte guarantee or whole-family qualification.

## B358: Ordinary SDK fanout destination order (C02.01)

Frozen ab9780cb native Windows x64 and Debian x64: PASS. Three registered ordinary destinations and three mixed-order input shapes: unique, adjacent duplicate, separated duplicate. Normal Python SDK send/wait_results preserves first-occurrence order in returned IDs/results, with exactly one real execution per destination per submission, nine independent child IDs, 36 receipt stages, three distinct logical groups. Independently reconciled 38/40 CLI records, twelve full audit results per host, seven source hashes and both pinned artifacts. This is ordinary SDK behavior, not raw transport duplication, scheduling order, other languages/policies or whole-family qualification.

## B359: Logical identity in full SDK receipts (L01.03)

Frozen ab9780cb native Windows x64 and Debian x64: PASS. All nine ordinary successful SDK pairs retain full public issuer receipts, including distinct logical IDs and seq; these match independent persistent audit, and each physical receiver entry and effect matches by message ID. 45/48 CLI records, 18 full audit outcomes per host, ten case source hashes, four Node and four Rust SDK source/manifest files, matching lock and native Rust fixture fingerprints verified. First-run receiver fixture expected a field not exposed by Python's public message object; corrected fixture to public receipt plus audit without using internal frame access. No claim of receiver-side logical identity exposure, failure paths, other policies or whole-family qualification.

## B360: One gated writer overlapping an ordinary page query (F10.03)

Frozen ab9780cb native Windows x64 and Debian x64: PASS. Measured public SDK request intervals overlap after a common gate (6.0647/18.904099 ms). Independent four-row snapshots allow old a,b or new c,a; both observed the complete new page, with before/after controls matching. Eight genuine storage receipts in four outer full audits on each host; physical SQLite rows, 14/14 CLI records, eight source hashes and frozen artifacts independently verified. Initial Windows fixture wrongly expected individual storage audits (not a product failure); corrected to genuine outer audits. This does not measure physical SQLite statement overlap, all interleavings or whole-family qualification.


## B396 - Historical diagnostics by entry (D11.03)

Original B257 evidence was independently rechecked without rerunning the kernel. On native Windows and Debian x64, the explicit checker rejects the isolated historical JSON row and identifies its exact original business message ID. A separate ordinary zero-domain boot on that copy actually answers its control ping; the malformed value remains unchanged after the check and that boot. The clean copy passes the checker and matches the original schema, audited result and business row; the malformed copy differs in the deliberately changed audit value only. The original case asserts preservation after each entry. Independent review confirmed the original 15/13 CLI records, one real execution and one durable audit per host, six original source hashes, frozen artifacts and B257 manifest/results/CLI fingerprints. Only the check and normal_boot_control variants are added to the original B257 witness; no on-demand query, full history scan, other corruption class or entire family is claimed.


## B397 - Native business message positive comparator (K09.01)

The original B107 native Windows and Debian x64 evidence was independently reconciled without running the product again. The actual public Python SDK request to provider.incoming/Object used the same valid input as the direct CLI control. Both returned the exact echo under distinct IDs. Each ID has a real provider entry and matching durable audit; the SDK call has source sdk_client, and the outer CLI receipt contains the genuine inner result. The original 26/22 CLI records, 15 independent durable audit rows and four real entries per host were reconciled against nine original Git blobs, frozen kernel/wheel artifacts and the original manifest/results fingerprints. Only native_message_control is newly bound to the existing B107 witness. No HTTP adapter, authentication behavior or entire family is asserted. Raw CLI SHA-256: Windows 80dc107f22429fb842fb29c216fbcec5bc4237317636fa0290e3a9433f2b3200; Debian 8c3863cbc638949bfb1899ed7790e420cfb520dd77d5ab8318045aab822a095e.

## B398: Known retained result after an allowed local wait retry (E06.02)

Frozen ab9780cb native Windows x64 and Debian x64: PASS. A normal Python SDK owner sends once and gets a local 250 ms wait_result timeout while the target is explicitly gated, with independently observed Started, one outbox row and no terminal. The target is released; its exact terminal callback and committed audit are retained while a separate retry gate remains closed. After that gate opens, the original owner invokes wait_result again on the same known ID and receives the actual complete matching receipt, not a repeated business request. Observed result slots are 0, 1, 1, 0; the one execution and effect, both durable audit rows, and cleared child live/outbox match. An independent verifier checked 15/11 CLI records, ten test source blobs and the two pinned artifacts on each native host. This is retained local result ownership in one connected Python SDK instance, not disconnect, raw transport measurement, retransmission, another SDK, eviction or whole-family acceptance.

## B399: Normal shutdown before new submission (L05.01)

Retrospective review of original B82 native Windows and Debian frozen ab9780cb. The normal shutdown gate explicitly invoked the Python SDK's public shutdown; the close hook then attempted two new submissions, both explicitly rejected locally with submitted=false while transport_closed remained false. Slots stayed zero; the subject route disappeared and its later cleanup reported was_running=false. Successful independent before/after target controls and exactly two durable audits reconcile with the original SDK/CLI results, including identity, logical ID, sequence and data. Independently checked 17/16 CLI records, seven original source blobs, pinned binary and wheel, and original manifest/results fingerprints on each platform. This adds only the normal_shutdown/before variant to the same B82 witness without rerun. No read/write error, abrupt EOF, already pending waiter, raw transport capture or whole-family qualification.

### B400 — Python known-ID classification (retrospective B398)

The same native Windows/Debian B398 evidence additionally establishes L02.03 `sdk=python, state=known_id`: a successful public `send` returns the concrete ID before a separate local wait timeout, and that exact ID appears in independent pre-release Started/outbox, target entry and terminal audit. Independent recheck matched the two original manifest/results fingerprints, ten test-source hashes and both frozen artifacts. No new execution; this does not establish possibly-submitted initial-send timeout, Node/Rust, or whole-family acceptance.

## B401: Normal observation discard counter (H08.02)

Retrospective original B305 frozen Windows/Debian evidence: the actual reported discard counter is zero at each of eleven ordinary worker0.echo completion sample boundaries, and all eleven observed Completed callback IDs reconcile exactly with independent CLI results, domain executions and durable audit rows. Sent/terminal counters each advance one per business request on the same instance, emitted increases, and timestamps are monotonic. Eight original source hashes, both artifacts, 23/19 CLI rows and original paired manifest/results fingerprints were independently rechecked. Adds only normal/discarded to B305; no rerun, no saturated or resumed reader, raw all-stream capture or whole-family qualification.

## B408: Known-ID waiter at normal Node SDK shutdown (L05.03; negative evidence)

Frozen ab9780cb, native Windows x64 and Debian x64, both FAIL. A public Node SDK send returns a real ID and the subsequent waitResult is entered without a local timeout. The independent gated Python peer has Started, one outbox row and no terminal. The source receives the actual sent/received/started receipts, then invokes its public shutdown normally. The onClose callback is entered on both hosts with one retained result and transport_closed=false. The source exits (0.145/0.129 s observed within the declared 5 s close envelope), but neither the waiter outcome nor the normal-close completion marker exists. Kernel diagnostics show source EOF and child exit after cleanup (Windows code 1; Linux signal 9). Therefore the required local waiter disposition is not evidenced; process disappearance is not proof of a resolved waiter. The target remains alive with the same Started state until separately released; its one real effect and completed audit, and a second independent successful call, are exact. This is a frozen candidate negative result, not a diagnosis of the current mainline or a claim that peer execution failed. First runs reported an infrastructure timeout waiting for the missing marker; retained. Revised fixture records the actual callback, process exit and independent peer completion before asserting waiter outcome.
Test commit 547391c93a59bcaa44ca739c691333fe13067908, tree 27e39c52a0d8e244908295289ec8f066fa217922. Independent verifier checked 11 source files, pinned native binary/wheel and Node entry, 14/12 CLI records and three durable audit entries per host. Raw manifest/result SHA-256: Windows 1c9c16c29cb45751fbf6de6830a2f1c8eded5d032c37bbfa4c82939159b1cb13 / bb11540331d2605c4933788609157d7d3c72c11e8145f7a5b39ef5203371b19f; Debian af71ef4d0e0bc6278ef4bb2eb778ba91479ed742b190ec52c55cba30b8b191cf / 83f80920b8523502ec7c49aaab8bb69675a476a7758af9f08c5c6eccde321215. No variant PASS, faulted-shutdown case, unbound-request case, other SDK, or entire-family qualification is asserted.

## B409: Independently timed handler execution (E07.03)

Frozen ab9780cb native Windows and Debian x64 first-run PASS. Actual handler monotonic entry-to-pre-return markers and independently measured CLI elapsed are separate. Baseline handler/CLI 5.580/38.242 ms Windows and 8.857/57.636 ms Debian; gated handler/CLI 525.114/547.989 and 533.360/572.457 ms respectively. A normal independent peer executes and completes during the actual Started gate before release, separate caller time 27.815/50.140 ms; declared controller hold at least 500 ms. Actual three durable terminal receipts, one peer execution, two handler entry/return pairs, three independent audit rows, 22/17 CLI records, nine source hashes and frozen binary/wheel plus raw manifest/results fingerprints verified. Handler span includes fixture instrumentation and waiting; CLI elapsed includes process startup and transport. No pure dispatch latency, pressure, performance SLA, full handler mix or whole-family qualification. Tested commit `70995c3ea2a0d5d2b9c73e7769a271b9292506c5`, tree `f96efbb324ef601adeaf9f144954ffbfaf4347ab`.

## B410: Ordinary invalid pagination input (F09.01)

Native Windows x64 and Debian x64 first-run PASS on frozen ab9780cb. An ordinary caller submits a fixed literal label instead of a pagination continuation. The actual public StorageQuery returns contract_invalid / invalid_storage_query with an explicit invalid-cursor-or-query-binding reason, no partial page or continuation. The original genuine page token is then passed unchanged under identical query parameters; all three actual ordered records appear once, and the final page has no continuation. Independent verifier matches seven real SDK receipts to seven corresponding outer CLI calls and durable audits per host, all eight stored columns for the three records before and after, read-only final SQLite, 15/13 total CLI records, seven source hashes, frozen artifacts and raw manifest/results fingerprints. No token decoding, alteration, signature manipulation, cross-owner queries, transport tests, or whole-family qualification. Tested commit `9a3c5d32a47cfdedb1c0a1c0fbe81c22a8a28900`, tree `7560aac7fde47e6904be7e5b6224794c0ae73c17`.

## B411: Reuse active-owner refusal evidence (D14.01)

B411 recheck, no rerun: D14.01 same_path and canonical_alias while the first owner remains active. The real second process exits with the exclusive-owner diagnostic for each ordinary spelling while the original remains alive and serves control pings; the already Started durable message, exact outbox row and absent terminal/effect are unchanged after each attempt. The frozen KernelLedger::open_with_db obtains the exclusive database-owner guard before opening SQLite or beginning startup recovery; the diagnostic is from failure to acquire that guard. The original request completes once after release; later a different owner serves one fresh call and preserves the original completed record. Independently matched both rejections, four ping replies, real user and peer receipts, three committed audit rows and zero remaining live/outbox, 20/18 CLI records, 11 exact original source hashes, frozen binary/wheel and both original raw manifest/results fingerprints. No same-time recovery race, link alias, unknown process ownership, proof of all disk writes or whole-family qualification. The original B173 witness and immutable test revisions are retained.

## B412 - Explicit historical check preserves adjacent healthy records (D11.04)

Native Windows x64 and Debian x64 first-run PASS on frozen ab9780cb. Three ordinary durable store calls produce three real executions and audit rows. Two disposable SQLite backups of the same actual history, one clean and one with only the middle audit data cell malformed. The explicit checker accepts the clean copy and rejects the malformed copy with the exact middle message ID and invalid status or JSON payload diagnostic. Both independent full logical dumps (35 lines each) remain identical before and after; both healthy adjacent history rows and the malformed row retain all original fields, except the deliberately malformed cell relative to the clean control. The original ledger remains intact. Independent verification matches three business receipts, three execution records, all eleven audit columns and all three stored record IDs, exact one-cell difference, final SQLite copies, 12/11 total CLI records, five source hashes, frozen kernel/wheel and raw manifest/results fingerprints. Explicit checker only; no normal boot, public history query, physical file-byte equality, other corrupt fields, in-flight recovery, or whole-family qualification. Tested revision db51bd2efe900c8f335181c5e5ec575d2c5005ed, tree 3977ce676c000eb8eb8ffcc37012104f15717600.

## B413 - Startup recovery rollback and two convergent restarts (D09.01, D09.03)

Existing recovery_outbox_delete_abort case requalified against exact frozen ab9780cb (earlier crosswalk retained only source-different PASS). Native Windows and Debian x64 PASS. A real isolated Started delivery and its outbox exist before owned test-host termination. The startup recovery outbox DELETE is explicitly aborted by a disposable SQLite fixture, confirmed by ConstraintViolation extended 1811 and named trigger; exact live and outbox values and absent audit are unchanged after refused startup. After removing the fixture, two successive startup recoveries preserve the same single old execution_failed/unknown audit with zero old live/outbox and no old execution replay, each permitting one independent fresh durable business completion. Independent verification matches three execution entries, two fresh CLI receipts and three final SQLite audits, both recovery snapshots and exact rejection, three distinct domain attachments, 24/18 CLI records, ten source hashes, frozen artifacts and raw manifest/results fingerprints. On Windows only the final owned TerminateProcess marker is retained in its fixed file; Debian retains both SIGKILL records. Statement abort, not crash during a recovery transaction, COMMIT failure, storage-media failure, multi-owner race or whole-family qualification. Tested revision b04cff9aba414afcb1378b512cb3906e4ab77a3d, tree 69c7fe59b875deca698a3b952ba82c8be67e40dc.

## B414 - Final ordinary diagnostic fragments at stream EOF (A06.02)

Native Windows and Debian x64 first-run PASS on frozen ab9780cb. A normal SDK handler writes 43 ordinary application-diagnostic bytes to each of its own stdout/stderr streams (one newline-terminated line and one final fragment with no newline), then explicitly closes both local diagnostic file descriptors while returning a normal business result over SDK. The frozen supervisor pump_lines_impl has explicit EOF handling for buffered bytes and the diagnostic path uses pump_lines_lossy. Four actual persisted SUBPROCESS log rows retain exact text, source eoflogger, stdout INFO and stderr WARNING; each appears exactly once. A separate ordinary worker completes before and after the stream closures. Independent verification matches actual emission/close markers, four observed records against read-only final SQLite, three durable CLI completions and audit rows, two worker execution entries, 21/15 CLI records, eight source hashes, frozen artifacts and raw manifest/results fingerprints. Only the final fragment at EOF and ordinary terminated lines: no invalid UTF-8, frame/protocol tests, abrupt host exit, pressure, physical byte tracing, general transport closure or whole-family qualification. Tested revision 5b676cca90ea68c93c758725d9815ee98b3d1f27, tree d171c1f552b417550692e22dea9d08d5ec08a071.

## B415 - Secondary synthetic write failure during startup recovery (D09.02)

Retrospective verification of the original B413 native Windows/Debian frozen ab9780cb runs. Actual recovery DELETE was rejected with SQLite ConstraintViolation 1811 and named trigger; independent pre/post snapshots of the same Started/outbox record are exactly equal and audit absent, while the original effect occurs once. Following fixture removal, final durable audits and two new independent business completions match. Rechecked ten exact tested source hashes, pinned kernel/wheel, 24/18 CLI entries, three execution records and audits, and unchanged original raw manifest/results fingerprints on each native host. This satisfies only D09.02 `synthetic_write_failure`, not `second_forced_exit` during recovery; the later controlled termination was after successful recovery. Updated B413 witness without rerunning or duplicating evidence. No claim of actual physical write failure, COMMIT fault or whole-family qualification.

## B416 - Ordinary null path lookup rejection (G04.02)

Native Windows and Debian x64 first-run PASS on frozen ab9780cb: ordinary public Python SDK StorageObjectGet with JSON null instead of the required string path returns contract_invalid / missing_virtual_path, with no object payload. Before and after the invalid lookup, normal string lookup returns the same metadata and bytes; the complete ten-column index row and single physical file are unchanged. Independent verification reconciles three distinct public lookup IDs, four outer business CLI completions and durable audit rows, 17/14 CLI entries, seven sources, frozen kernel/wheel and original raw fingerprints. Only the null (wrong-type) path class; no invalid string syntax, path traversal, cross-owner, write/delete, other SDK, or whole-family qualification. Tested revision f1c91e4295119272df8a5f83125b796b3160f327, tree aff3eff08562c06b5ae40bdd88284c9591cabe0e.

## B417 - Diagnostic UTF-8 replacement (A06.02)

Retrospective B417 review of original B42, frozen ab9780cb native Windows and Debian x64. The frozen supervisor diagnostic decoder explicitly uses UTF-8 replacement. Independently matched exactly two retained diagnostic records (stdout INFO and stderr WARNING, each attributed to noisy) in the original text log and final read-only SQLite hub_logs, with one replacement character each. Two ordinary worker calls before/after are corroborated by their CLI receipts, execution entries and durable audits. Both native artifacts, seven original source blobs, 14 CLI records per host and original canonical manifest/result fingerprints independently verified. No new run, no credit for any other input, protocol/frame behavior, EOF, pressure, throughput or whole-family qualification. Tested revision 13748da34cec3373be955e26c4863a81a88c7b2c, tree 958282454aa86a52fcab9cec7640d7d98642b1cf.

## B418 - Fresh-domain registration count refusal (B03.02)

Native Windows and Debian x64 first-run PASS on frozen ab9780cb. One fresh Python SDK domain declares 129 ordinary, individually valid distinct handler contracts, one above the published maximum of 128, with no previous route for that domain. SDK registration returns contract_invalid / handler_contract_limit, field handlers; no Ready hook or slot execution. Three complete directory samples for the fresh domain remain empty before and after the refusal; three peer directory samples are identical, and two ordinary peer calls before and after actually complete. Independently reconciled the batch, original SDK receipt, six catalog observations, two actual entries and durable audits, 18/16 CLI records, eight exact source blobs, frozen kernel/wheel and original raw fingerprints. Does not claim continuous observation of an internal transient, other limit axes, other SDKs, resource budgets or full-family qualification. Tested revision b2cc4c00a1eb63e57ff97e876f31a575a3bc2e07, tree 07d34f140e577707edc6bfef4c4d70e1186d3119.

## B419 - Owner-local missing-object stat failure (G06.01)

B419 retrospectively qualifies only the actual stat operation of the retained original B101 evidence. In frozen objects.rs, the ordinary StorageObjectGet path calls std::fs::metadata on the authoritative physical object and returns GetOutcome::FileMissing when metadata fails; router.rs maps it to execution_failed / object_file_missing. Original fixture physically moves the named owner-local file, asserts absence and unchanged index and neighbors, invokes ordinary Python SDK get_object (before opening any stream), then restores the original bytes. Independently rechecked both native source sets and artifacts, 16 CLI records and six durable outer business audits per host, exact absent-file reply and two neighboring controls, three restored indexed file identities, physical content and original raw manifest/result fingerprints. Intermediate index equality is the original executed test assertion, not a separately retained index snapshot. No new product run or duplicate run fingerprints; no credit for rename failure, other stat errors, permission, staging, physical medium, other SDK, or whole-family qualification. Original tested revision bc3336a9a3a7fb829113123f3113c435f14d4b82, tree 2077836734230c761bc88434d622aef07c664587.

## B420 - Ordinary business surrounding invalid attach (K08.04)

Retrospective review of original B180 native Windows and Debian x64 on frozen ab9780cb. Two ordinary schema mistakes (unknown field and wrong boolean type) return invalid_spec. Frozen control.rs rejects the DomainProcessSpec conversion before applying it. Four successful durable calls directly bracket the refusals in recorded command order; four nonempty original route samples are identical, the original PID is retained, and the candidate directory remains empty before valid attach. One valid candidate then registers and executes. Independently matched all five CLI replies, actual business entries and persisted audit payloads; 33 CLI records, eight original source blobs, both native frozen artifacts and original raw manifest/result fingerprints per platform. Same tested tree d9490f70c362a5f91230acd2b11a8d2ac848af4a (Windows revision 119d4492d45d0945e980687080f80bffbc64e280; Debian equivalent-tree revision c8a0133a1fb6fb514ae4c08f6f28bffe13d53393). No rerun or duplicate run fingerprints; no credit for exact-field wrong-type A02.02, other control errors, stream recovery, or whole-family qualification.

## B421 - Rust synchronous log callback panic isolation (L07.01)

Frozen ab9780cb native Windows/Debian x64 first-run PASS with an offline consumer built from the previously verified released atelier-sdk 0.0.9 crate (SHA-256 4d52e0f9a750c88e2163e8c1378b6782eca054200367ea72f81e6a9c9fd27c21). Frozen Rust SDK emit uses catch_unwind for each callback. Two deliberate panics in the subject first callback are independently corroborated by both raw diagnostic log and persisted subject log; the second callback and an independent peer receive all five active events with identical payloads. Two canceled-window events appear only at the peer; new events arrive after resubscription. Verified seven committed producer logs and two panic diagnostics, 24 exact completed CLI/audit payload pairs per platform, 35/37 total CLI records, eight test source files, six pinned SDK source files, actual built binary and matching Cargo.lock hashes, kernel/wheel and raw manifest/result fingerprints. No other callback modes, high volume, resource reclaim, guaranteed replay or whole-family qualification. Tested revision fc1a32af40771e4865ae7b0c2d31dc76c8933f99, tree 192afb422044da8bf1183059ed26c6fe44eaa8ca.

## B422 - Bounded synchronous Rust callback progress (L07.01)

Frozen ab9780cb native Windows/Debian x64 first-run PASS from verified released Rust SDK 0.0.9 crate. Ordinary synchronous subject on_log callback holds a bounded test-owned gate while producer completes a second log emission and the independent peer receives both events before release; marker timestamps independently show 95 ms Windows / 392 ms Debian actual gated intervals (20 s deadline not elapsed). Subject catches up once after release, one canceled event appears only at peer and resubscription receives a new event. Both hosts reconcile full payloads, five durable producer logs, 17 CLI business/audit pairs, 28/30 total CLI records, eight sources, six frozen SDK files, actual Cargo executable, pinned crate/wheel/kernel and matching lock fingerprints. No throughput, long stall, large-count, guaranteed replay, resource reclaim or whole-family qualification. Tested revision a0d4dad49d165e0f8ab4fbd6ef9984d351522e6a, tree 1a1dd818d537bc14426b637aba25e465cfd28d64.

## B423 - Public history query under actual writer lock and after drain (E08.02)

Frozen ab9780cb native Windows/Debian x64 first-run PASS. An ordinary seed log is committed before a bounded isolated main SQLite writer lock; independent contender reports SQLITE_BUSY before and after the public Python SDK QueryLogs call. One new ordinary log is independently observed as committed in the separate spool but absent from main history. The Ephemeral QueryLogs returns the exact existing history during the actual lock (86/89 ms held), with the pending spool row unchanged. After rollback releases the test writer, import cursor advances, the pending record drains and the third distinct QueryLogs receipt returns both logs in order with exact payloads. Two ordinary durable peer controls complete before and after, independently matched to handler entries and audit payloads. Verified 3 SDK queries, 20/14 CLI records, 2 durable audits per platform, nine exact source blobs, spool/main integrity, zero live/outbox, original raw fingerprints and frozen artifacts. Only query while lock_held and after drain; no long lock/load, full combined stress, throughput, guarantees about every query or whole-family qualification. Tested revision c8a11212859e3276b534dbfd5a86935e3a094b46, tree e48c5ca531a5416d3920726bd0127a5693a1d033.

## B424 - Known Rust SDK ID after local wait timeout (L02.03)

Frozen ab9780cb native Windows/Debian x64 first-run PASS using verified released Rust SDK 0.0.9 crate compiled offline. Public send returned a concrete message ID; real Sent/Received/Started receipts and one independent target entry precede 250 ms wait_result local_timeout with submitted=true (the error itself has no message_id, the caller already owns the ID). The independent pre-release Started and outbox rows contain the same ID; no effect or audit yet. Release gate, terminal receipt and full durable audit become Completed once, same ID, no live/outbox; a second wait_result on the known retained ID retrieves that result, not a new submission, result slots 0/1/1/0. Independently verified both full durable audits (inner and outer), 12/10 CLI records, 11 sources, six frozen Rust SDK files, exact crate/kernel/wheel, compiled executable, identical lock and raw fingerprints. No possibly-submitted initial-send timeout, no close, no repeat submission, no other SDK, no whole-family qualification. Tested revision 9e51f84232ea667b48afc7065e06ecc063eb210e, tree b7607bf4f70ffa7a65360acf5ea0e16ae0f4fd11.

## B425 - Owner-local C4 overwrite rename failure (G06.01)

Frozen ab9780cb native Windows/Debian x64 PASS after correcting fixture assumptions (first run already returned actual rename error; frozen sync request errors omit message_id, public file metadata omits internal object_id). Owner-local disposable test object: move original bytes aside, create nonempty directory at its known physical destination. Ordinary Python VFS overwrite closes a real flushed staging file; kernel rename actually fails (Windows OS error 5, Debian OS error 21), public execution_failed/object_put_failed with object_rename_failed reason. Complete two-row index is unchanged, original and neighbor bytes preserved and pending stage retained. Restore original file, read normally, explicitly retry put_object using retained stage; same indexed identity/physical path now contains replacement bytes and unchanged neighbor; staging consumed. Independent recheck matches seven outer CLI receipts and full durable audits, 20/17 total CLI, seven original source blobs, frozen artifacts, final physical bytes/index and original raw fingerprints. Only overwrite rename failure, not a new-object create failure, crash, permissions repair or entire family. No production changes. Tested revision 94260ed2342aab04f749d4dd79d35fe62a792715, tree be16f248145a6d6bc42925e52f9c24f93346db71.

## B426 - Control state lookup during SDK rolling update (K10.02)

Frozen ab9780cb native Windows/Debian x64 PASS. During an actual SDK supervisor rolling update, candidate on_start holds a bounded Ready gate. Two independent public control list commands complete while gate is closed and original update is pending, each returning the original Active PID; full public handler view remains original instance/schema. Ordinary old-generation business completes before gate release. Released candidate becomes active with a different PID/instance and disjoint new schema; SDK UpdateDomain result agrees with control list and public route. Independent recheck reconciles four raw control list samples, three full route samples, three genuine business entries/effects and five full durable audit payloads (three business, inner UpdateDomain and outer manager), 36/29 CLI records, nine source blobs, fixed artifacts, raw fingerprints, zero live/outbox. Initial attempts were fixture errors, not kernel failures: CLI list excludes routes; reserved held value invoked an unrelated target gate. Both corrected without product changes, raw attempts retained. Only sampled state during this SDK-initiated gate and after transition; no universal simultaneous snapshot, concurrent mutations, other interfaces or whole-family qualification. Tested revision 72a9c6ebdd36dc57c2a6c16c7906cf42d9c51475, tree 24eeb1a8f6669d7530820adc8ef8737b4de59145.

## B427 - Unrelated business and control after actual log drain (E08.02)

Frozen ab9780cb native Windows/Debian x64 first-run PASS. Isolated main SQLite BEGIN IMMEDIATE independently evidenced SQLITE_BUSY both before and after the held probe (90/95 ms). One real ordinary log committed to independent spool; no corresponding main record before release. Full public handler discovery and unrelated ordinary Ephemeral SDK request complete while lock and pending log remain active. Release writer, actual import cursor advances, pending entry clears and exact main history appears; repeat full control lookup and distinct Ephemeral request after drain, same route and two exact target effects. Independent recheck matches three full route samples, two SDK receipts/entries, two bracket Durable CLI receipts with full audit payloads, 32/23 total CLI, ten source blobs, fixed artifacts, raw fingerprints, both DB integrity checks and zero live/outbox. Only new E08.02 drained control and unrelated route variants; held observations are controls, no claim of Durable progress under lock, mixed/long lock pressure, WAL starvation repair or whole-family coverage. Tested revision f1613023241601d1325693538e50df9b5c2ff6ce, tree e7ba3315bc0c593a17a02ae8dbc9a9a039a89c2b.

## B428 - Storage deferred COMMIT rollback (F06.02)

Frozen ab9780cb native Windows/Debian x64 first-run PASS. Test-owned deferred foreign-key constraint calibrated with a successful INSERT and explicit SQLITE_CONSTRAINT_FOREIGNKEY at COMMIT. A scoped AFTER INSERT trigger on the actual storage field registry checks that the updated subject row already contains the new field, then inserts the deferred child. Real public SDK StorageInsert upsert returns execution_failed/storage_execution_failed with FOREIGN KEY constraint failed; complete two record rows and all four registry entries unchanged, deferred child absent and public subject read returns old value. Remove just the fixture constraint/trigger; explicit new request succeeds in same host, existing neighbor unchanged, subject new value and exactly one added field registered, public read agrees. Independently matched seven SDK receipts with seven outer CLI replies and full durable audit payloads, 15/13 CLI records, six source blobs, pinned artifacts, raw fingerprints, final DB and zero live/outbox. Only F06.02 failed storage COMMIT, not statement abort, process interruption or complete-family qualification. Tested revision fce2c199a43f4ada69ca284cfd35920373827bbc, tree 1322afb2aee33b0230d284a1e2744628d41a2148.

## B429 - Ordinary HTTP and CLI business parity (K09.01)

Frozen ab9780cb native Windows/Debian x64 first-run PASS. Test-owned runtime explicitly enables documented HTTP invocation on OS-assigned loopback-only 127.0.0.1 port, verified from actual startup output; no environment proxy, no production listener. Public CLI envelope, actual HTTP POST envelope and another CLI call carry identical ordinary business request; HTTP 200 application/json body is original Completed receipt with same target/type/policy/result as CLI, three distinct logical/message IDs, real handler executed three times. Independent recheck matches complete raw request and response, three actual entries and full durable audits from same invocation source identity, 11/9 CLI records, seven source blobs, pinned kernel/wheel and raw fingerprints, DB integrity and zero live/outbox. Only K09.01 valid HTTP adapter sample, not authorization/schema/bounds/error behavior or other HTTP interfaces or whole-family qualification. Tested revision abecd04417a835057341592e7da7c6a33b1ed00b, tree b167e276b8fe1946253185181090b3dbb5a97d9c.

## B430 - Independent business during a gated durable handler (E01.05)

Frozen ab9780cb native Windows/Debian x64 first-run PASS. One ordinary durable target handler actually entered a bounded release gate, with persisted Started and exactly one outbox row, no terminal audit or business effect. Independent worker0 Echo call completed while the gate remained closed and caller active (33.154/56.788 ms observed call duration, not a latency guarantee); pending state was unchanged. Release produced one original Completed and one effect, independent before/during/after calls each executed once. Independent recheck of four receipt payloads/audit rows, three ordinary CLI responses and one held raw response, 21/16 total CLI, nine source blobs, pinned artifacts, raw fingerprints, integrity and zero live/outbox. Only E01.05 slow/gated target with unrelated probe, not queue overflow, saturation, resource pressure, latency SLA or whole-family qualification. Tested revision 832cc5e0d3a7c438ded937a3553e46dca4064f56, tree 4bb9212421bdc344bc8a70974d7452a7119f9486.

## B431 - Explicit registry protocol message projection (B09.01)

Frozen ab9780cb native Windows/Debian x64 first-run PASS. Explicit documented kernel.registry/QueryHandlers generic public SDK request (not the query_handlers convenience method) returns original Ephemeral Completed receipt for default full business, explicit business directory and built-in storage directory. Each body exactly matches both convenience SDK and local control projection, independent field/contract shapes and typed examples verified. Discovery produces no business execution; separately invoked real Primitive request executes once. Independent recheck three direct protocol receipts, four outer CLI/durable audits, 24/19 total CLI, nine source blobs, pinned artifacts, raw application witness fingerprints, integrity and zero live/outbox. Counts the explicit native protocol message through supported SDK transport only; no hand-built frames, raw transport/framing, authentication tests, all built-ins or whole-family claim. Tested revision bd711ac85cdd9145687250629b0b8c97ea465054, tree 54053025a46bd2ef782c770bfe445afd249b87ef.

## B432 - Separate receipt dispatch markers from business time (E07.03)

Frozen ab9780cb native Windows/Debian x64 first-run PASS. Two ordinary Durable requests from an already running SDK sender to one real timed handler, baseline and bounded 200ms gate after Started. Four actual receipt stages per request, immutable message identity and independent same-host monotonic source-before-request, actual target entry/pre-return and source-result markers. Sent-to-Started receipt timestamp delta Windows 10/8 ms, Debian 27/26 ms; submit-to-entry 11.371/9.982 and 27.827/27.137 ms; actual handler service 4.229/240.846 and 8.977/244.659 ms, separately measured full source call 23.833/260.007 and 70.204/290.290 ms. Independent recheck four terminal audit payloads, eight true receipt markers, four target entry/return markers, 20/15 CLI, nine source blobs, pinned artifacts, raw fingerprints, integrity/live/outbox. E07.03 dispatch timing via Sent-to-Started and application submission-to-entry; neither is pure internal router execution time; no SLA, pressure, throughput, long-term or whole-family claim. Tested revision 5f4075b215efb5c342a21b7cc982d9df3cbf1762, tree c9446be59aaa8232b509f7040341ddb5f4b6fa05.

## B433 - Small C4 receiving-domain digest (G08.02)

Frozen ab9780cb native Windows/Debian x64 first-run PASS. Ordinary Python SDK source sends a 1024-byte VFS object reference; receiving domain actually reads the source bytes in 73-byte blocks and independently reads its different 23-byte object at the same virtual path. Receiver SHA-256 and owner/path/size match known bytes, authoritative return and independent physical bytes/object index. While receiver is gated, the persisted delivery contains only the C4 reference, one Started state and one pending outbox; after release the same ID completes. Independently rechecked four terminal audit rows, both physical objects, source/receiver and outer raw replies, 21/17 CLI, eight source blobs, pinned artifacts, integrity and live/outbox zero. G08.02 small receiver_digest only; persisted reference is not actual wire-size measurement, no large payload, throughput or full-family claim. Tested revision 2a42b9f563f398cf37cd1a9fc8a338c0bedf9a7a, tree 7751c93a31cf6bdd131d67be23a9f82765624982.

## B434 - Paced ordinary business with observation subscriber (E03.03)

Frozen ab9780cb native Windows/Debian x64 ordinary unsaturated control PASS after fixture correction. Actual SDK observation subscriber active; six paced Durable CLI calls alternate two independent workers, at least 200 ms apart, next only after previous four live observations consumed. All 24 distinct events match source receipts, all six physical business entries and exact terminal payloads, zero dropped_total, seven durable audits including the actual subscription control, integrity and zero live/outbox. Independently rechecked 23/19 CLI, eight source blobs, pinned artifacts and raw fingerprints. Initial 9e4a97d test FAIL on both hosts due to omitted subscription audit; independently verified first failed runs had all 24 events, six valid calls and exactly one legitimate preceding subscription audit. First manifest/result SHA-256: Windows 14b26ffedf2c58a916efdffe18651362a4e2dcbc3cd867423b26379bb0153dc7/2b7160a6efeb65849614a6b8332ac9ed3a963676ca4585627e318cd5cd8df040; Debian 1be61315648ad9f8e74107e23ee29afe504a0b7f3635effef4652045d96853f3/24df5762dac63d7fadd3e11a1e2473fbe357a5f874a053277ce48f139ae9b78a. Corrected fixture asserts the baseline instead of ignoring extra audits. E03.03 not_saturated/steady control, not actual queue capacity measurement, pressure, throughput, saturation, causal loss or whole-family claim. Tested revision 96be3885533d85dc1f1f6a02148eceb33a90fc9f, tree 42deae7f98ae05b7bbe799b352559f6e9cd2a5ea.

## B435 - Retained C4 staging and cold committed readback (G09.02)

Frozen ab9780cb native Windows/Debian x64 PASS. Isolated known C4 overwrite rename failure (OS 5/21) retains flushed staging and two original object rows. Restore fixture destination; detach old SDK process, observe its exit and empty routes, then reattach a new generation/PID. Cold public get/read returns original committed bytes while exact replacement staging remains intact; neighbor unchanged, no retry submitted. Independent verifier checks six terminal audit rows, both indexed physical files and retained staging, both attachment PIDs, raw witnesses, 34/26 CLI, seven source blobs, pinned artifacts, integrity/live/outbox zero. Windows initial infrastructure-only missing psutil failure (manifest/result SHA-256 9fbdbda1e98718cb9c1405e1d66c2445fc8e41811b8789a951b50902d66f165a / 7116bfed0e7d144d0402f18e9338a9d011350c2a74dcdfc555e4b552b55919d6); same test commit rerun with cached psutil 7.2.2, no product/test-source change. G09.02 retained staging/readback after reconnect only; known failure, not uncertain put outcome, no automatic retry or full-family claim. Tested revision 8d94173772888172eb4dad5d3c14e35c8fc4cf5e, tree 3b95b2d2fb713aeed608dc118c1f03581d404ee0.

## B436 - Declared large C4 receiving-domain digest (G08.02)

Frozen ab9780cb native Windows/Debian x64 first-run PASS. One declared large 256 MiB ordinary object, generated/written in 256 KiB chunks, sent by normal SDK VFS reference between real domains. Recipient streams 268435456 bytes in 256 KiB blocks and measures SHA-256 d31c1ee83a30b4e6156964bcf49309a575d1c34451680e28a6ea0eeba7e81cdd on both hosts; separate same-path 23-byte local control remains distinct. Independent streaming hash of physical file/index matches predetermined data and receiver result; while receiver gated, one actual Started and pending outbox has exact C4 reference, then same ID completes. Independent four audits, both objects, 22/31 CLI, nine source blobs, pinned artifacts, raw fingerprints, integrity/live/outbox zero. Only G08.02 large/receiver_digest/declared_large: persisted reference is not actual wire measurement; no 1 GiB, throughput, saturation or whole-family claim. Tested revision 512d05455b32905ef75d0633b2bcdc710adcbb28, tree 437d1c2052f50b53e72b55fa95be6e4757cc4b05.

## B437 - Persistent delivery drain after normal SDK close (E06.03)

Frozen ab9780cb native Windows/Debian x64 first-run PASS. Ordinary Python SDK source submits one gated Durable peer request; actual Started and exact persistent outbox row are present. Normal SDK shutdown callback records no transport fault; source PID exits and its public route disappears, while the still-running target retains the same pending record and outbox row. Target gate released, same ID completes once, durable live/outbox return from 1/1 to 0/0 baseline; two subsequent ordinary target controls complete and queues remain empty. Independent verification of five terminal audit rows, four real target executions, four CLI receipts, attachment PIDs, route removal, 21/15 CLI, nine source blobs, pinned artifacts, integrity and raw fingerprints. Only E06.03 sdk_close/kernel_queue persistent delivery control; not internal transport queue measurement, local SDK slot reclamation (source still owned one result slot at callback), stress or repeated-close trend, whole family. Tested revision 60882babf27271cf171e1c13b1b76bfeea24ac50, tree 3325d444a6a17cde596e4cf156cfb6b3f1657ac7.

## B438 - Native resource observations during ordinary repeated lifecycle (J14.03)

Frozen ab9780cb native Windows/Debian x64 first-run PASS. Three ordinary attach/call/detach warmup rounds then three baseline root process samples and ten further ordinary rounds, each with actual active sample and post-exit/drained sample; constant keeper route/PID, exact 13 worker executions and two keeper controls, 15 durable audits, live/outbox/object counts zero after every round, legitimate audit growth separately counted. Native Windows baseline RSS/handles/threads [11608064,99,15], active counts 111/19 every round, drained counts 99/15 every round, last drained RSS 12005376 (+397312 bytes); Debian baseline [14712832,25,13], active counts 31/17, drained 25/13 every round, last RSS 15142912 (+430080 bytes). RSS is not flat, but no three consecutive drains exceeded predeclared max(32 MiB,15%) warning and no monotonic count warning (net growth >=3 with nondecreasing samples). Independent audit, exact control snapshots and PIDs, 142/114 CLI, 8 source blobs, pinned binaries, raw fingerprints, integrity and zero live/outbox/objects. J14.03 RSS, handles/FD and threads baseline/periodic/post-drain only; short low-load root process attach/detach, not 1000 cycles, rolling update trend, full process tree, proof of no leak, stress, or full family. Tested revision ed19105f185fef78b6b0136c16d34e93de76b6cd, tree d86b1433d2b61b4b53bcb2b332036d9eccf306d8.

## B439 - Local staged mid-write error unexpectedly adopted (G05.01; negative evidence)

Frozen ab9780cb, native Debian x64, first run FAIL. Isolated ordinary Python VFS writer for a new object first flushes 1,024 bytes; a process-only temporary file-size limit of 4,096 bytes then causes real OS EFBIG (27) on a further write. The controller independently reads exactly 4,096 partial bytes, SHA-256 45ee57b86e56ff4a13140ed110b97d06eb1368777ca5e8e75eda95d5feb2e3b0, before close; no index row yet. No actual host volume exhaustion. The application-observed write fails, but ordinary SDK close returns successfully and the previously unindexed partial file becomes an indexed 4,096-byte public object. The public get/read, retained physical bytes and SQLite index exactly match the partial hash. Existing committed neighbor remains unchanged; after restoring the process-local limit, a new independent ordinary object writes and reads correctly. The outer fixture handler's Completed receipts report observations; they are not a claim the failed write succeeded. Independent verifier reconciles eight outer CLI calls/audits, 18 CLI records total, seven source blobs, pinned native binary/wheel, three actual indexed physical files, zero staging, integrity and zero live/outbox. The failing assertion remains intact. This establishes an unexpected partial-publication outcome in the frozen Python VFS writer, not a current-mainline finding, not a Windows run, not all write-failure mechanisms, and not a G05.01 PASS.

Tested revision 2250c1f4d0c149ead616e7956a429804e22206f3, tree f33c645d06563ab9b0dd0c237f3bbe5ae09b7852. Debian raw manifest/result SHA-256: 64fce9c0c7a0e5671b11fe816f98b6d5efdc447dcad1899697a4be5747114782 / 93174e7200b6e9d7022b79b800554f3677e505e8223ee25f14a83c55e2aa4579. Before-close, after-close and client raw evidence SHA-256: 5dca83e99448642120ad55d3255e31cf8313b1281e0ea1b17dad4e5ec05f468e / d2b83518c27f032671d4bbd15d7b4f82b2cfcf18689713f95e5095a5149df66c / aeede3c00e913078b0b9d538fcbeae00f01c58e1209b7d048b3331153a8d9518.

## B440 - Index existing terminal deferred COMMIT failure evidence (D06.02)

Re-audit, not a new execution. Original B145 `failed_commit_preserves_prior_success` native Windows and Debian x64 PASS on frozen ab9780cb, tested tree d23ea7945e1a57a5eb427253fd822e1aa235c5a6, original Win source ce75fafd8e7c6d97261fb26bde2bfc6bf5b3bc65 and Linux 2527d3499b6e83adaec354e1ddf0636120def20a. Exact original manifest/result fingerprints and ten source blobs matched. Independent check of each platform's 16 raw CLI records and three actual worker executions: deferred-FK COMMIT failure for the same executed message gives `execution_failed/kernel_persistence_failed`, `persisted=false`, no Completed receipt; saved private ledger and read-only query of a forensic copy of the original DB retain exactly Started and one persisted outbox row for the failed message, no terminal audit; the deferred child remained absent. Baseline and distinct legitimate follow-up have Completed audit; unrelated prior successful row and public read are intact, SQLite integrity ok. Original B145 evidence already credited E04.03; add exact D06.02 `fault=deferred_fk_commit` tuple to its single index entry, not another run/module or claim of recovery/replay, other terminal-fault variants, whole family or current merged kernel. Original fingerprints remain bound in witness B145.

Independent raw diagnostic/CLI/worker/storage SHA-256: Windows `0a7f0b16b2d5d889378c57ebe2c75f713fde79f3d66616db2ad17b4a4766c47f` / `a654fba82676b1a5185df982d3b8b94f0cce09593c20d9eecc51bad5b7b2fdd5` / `35591b37a580ae81a051ffea4e7c8aa8fd7b00c5cd31f4d33b34d180834d6086` / `e5c1eb38ad8bc289e382d4ccd4e98c0061613515da1271bb0815e84d3cde6532`; Linux `66d7b21317b7f251aa174abf29d5f20b6cc20c287024eea4b87447980ade651a` / `cde758584a7ddef918f6502f4bcb29a6fc99c17ded3607bebabab526c93e5f69` / `bd11ad4278cb58ccbf9508050dd2909fff52e96af85a6b954be029ae4edbec06` / `4b1bad6fd8452825e9507d1d5adb51ab7240237cf24d7e9a1c19565d8511dfe8`.

## B441 - Live terminal DELETE FROM messages abort (D06.01 / D06.02)

Frozen ab9780cb native Windows and Debian x64 PASS on the same exact existing module `terminal_messages_delete_abort`; earlier source-different records were not counted. Ordinary baseline Echo Completed, SQLite trigger aborts actual terminal DELETE FROM `messages`, the business handler executes exactly once for the failed ID and source returns `execution_failed/kernel_persistence_failed`, `persisted=false`, marked SQLite error. Saved independent private ledger snapshot before restarting shows Started, exactly one outbox, no terminal audit; no successful client receipt. Remove isolated fault trigger; terminate only owned test kernel (Windows TerminateProcess / Debian SIGKILL), restart, same failed ID gets `kernel_restarted_with_inflight_delivery` unknown-result recovery without replay. Baseline and new distinct healthy call have exactly one Completed audit each; independent final DB copy checks three audits, no live/outbox, integrity ok. Each run independently binds 10 source blobs, pinned native binary and SDK wheel, raw CLI/cutpoint/actual worker executions (Windows 17 and Debian 15 CLI). Count only D06.01 delete_live/statement_abort and D06.02 delete_live_abort; no deferred COMMIT, precommit_exit, physical storage failure, D06.03 or whole-family pass; no new executable module. Tested revision 962378100fd7e7e538652a34fce8bd698ef59c65, tree 22f90bfbc42b336e02eb99959a23c0e0b8fb2a8d.

windows manifest/result SHA-256: `5f02d8d2ae61809900c53711699ed836b92c20a6134020afc0211ef297b6491f` / `9fde7964fa4ee405060dd66366b231b710aeb2f86b0505ade3ee7a3a23e75477`; checks/CLI/execution: `b3b8a0934d25a41da492713adc00cfa72e45343f0bff3d3225ec078cc76d988c` / `3a62a5746baef06025cc9104b49a8c649cd03b702fb41ef6ddeb6fd4b616d990` / `43f82286dc9efcab9149854fbc9b4f385b804dc53c4d72be977781a369750433`.

linux manifest/result SHA-256: `1570b1acfc768e06cacef711150481d673e6f2668fb0cb0cd4fcf19a10070333` / `b1b801db00a5cea4dc5027c37930fcfad5b5b57f13f29fd5d25e7c308f469caa`; checks/CLI/execution: `c0166f1450c1b79691302f89f7093ffc500558e6a4d1d1461b0b54a11ac1afe0` / `d117d4731d5713f89483d7d99e035d26e804adcabc00a555c1b25935e56d7e3d` / `dd5e301b0f90cb48820381da3285bee722a3565f8b7870113f08bd9fdda4d4ba`.


## B442 - Live terminal DELETE FROM kernel_outbox abort (D06.01 / D06.02)

Frozen ab9780cb native Windows and Debian x64 PASS on the same exact existing module `terminal_outbox_delete_abort`; earlier source-different records were not counted. Ordinary baseline Echo Completed, SQLite trigger aborts actual terminal DELETE FROM `kernel_outbox`, the business handler executes exactly once for the failed ID and source returns `execution_failed/kernel_persistence_failed`, `persisted=false`, marked SQLite error. Saved independent private ledger snapshot before restarting shows Started, exactly one outbox, no terminal audit; no successful client receipt. Remove isolated fault trigger; terminate only owned test kernel (Windows TerminateProcess / Debian SIGKILL), restart, same failed ID gets `kernel_restarted_with_inflight_delivery` unknown-result recovery without replay. Baseline and new distinct healthy call have exactly one Completed audit each; independent final DB copy checks three audits, no live/outbox, integrity ok. Each run independently binds 10 source blobs, pinned native binary and SDK wheel, raw CLI/cutpoint/actual worker executions (Windows 18 and Debian 16 CLI). Count only D06.01 delete_outbox/statement_abort and D06.02 delete_outbox_abort; no deferred COMMIT, precommit_exit, physical storage failure, D06.03 or whole-family pass; no new executable module. Tested revision 962378100fd7e7e538652a34fce8bd698ef59c65, tree 22f90bfbc42b336e02eb99959a23c0e0b8fb2a8d.

windows manifest/result SHA-256: `57dc7f527f627986ee1ff5ca5a3545a92e280eace21b70bc45da011084751827` / `b63569e9eb6998d52f058572dd15afb361ad57dc7edd312b8e05816917874c8f`; checks/CLI/execution: `a480acf162592fb1a85205707230523b7d4983cdc489b41732f37ba42271596d` / `2390b87cf8909a38cc3a1b7d41c6ec233311725aec35f611e30d32b9ec9eb479` / `9133c236dbdd3832910e8e678774b5c651b3864404401c6f7deb7ea9cc81e8be`.

linux manifest/result SHA-256: `25733e6ddc13ed63d6dfae950d9bda758948290501c1048ad4af5ca61bd21f13` / `ff8cf61f402d40f753a2a8423005d694855adde4e9751d9019a098b5345584cc`; checks/CLI/execution: `cb9c6804288175ae553e594dde86c16ced187e02c003f02720d071bdc89a3162` / `8ad5c87d675e6a4180b07ecc563659f2a843fc4196aeca413e7d9424c60faa49` / `f41abc0dd75cd04edbd65267ad701e8d568d0b8a9f3699a3b311a2cca8de247d`.

### B145 supplement: exact deferred COMMIT cutpoint

Evidence re-index only, not a new execution. The exact original test source `ce75fafd` / `2527d349` at identical tree `d23ea7945e1a57a5eb427253fd822e1aa235c5a6` calibrates the deferred foreign-key fixture by successfully executing INSERT and then requiring COMMIT itself to report SQLITE_CONSTRAINT_FOREIGNKEY. The actual terminal DELETE trigger creates that deferred violation; the previously verified B440 raw native Windows and Debian evidence shows the actual executed message receiving failed terminal persistence, no success receipt, retained Started and outbox, no terminal audit or deferred child, and unrelated controls completing. Credit only D06.01 `point=commit_failure, fault=deferred_constraint` in the existing B145 witness. No new module, run, fault mechanism, pre-COMMIT process exit, recovery claim, family completion, or current-mainline claim. Original raw fingerprints remain unchanged.

### B443: terminal audit INSERT statement abort

Existing `terminal_write_failure`, frozen candidate ab9780cb, exact tested source 8bf4ea3e186397cec4f703ad7e5916013d530188/tree 68fb1fc9d72334e3d5c0beb904089bc2e4d38dd3. First matched native Windows and Debian executions PASS. A fixed isolated SQLite BEFORE INSERT trigger on completed worker0.echo audit raises `lab_terminal_abort`. The actual handler executes exactly once; CLI returns execution_failed/kernel_persistence_failed, persisted=false, unknown; the Started row and one outbox remain with no terminal audit. After removing the trigger and terminating only the isolated owned kernel, restart records one execution_failed/kernel_restarted_with_inflight_delivery for the same ID, no replay; independent before/after controls both Complete. Independent verification matched ten source blobs, frozen binaries/wheels, all three raw business receipts and handler executions, and a forensic copy of each final ledger (three audit rows, no live/outbox, integrity ok). Windows 18 CLI records, Debian 15. Credit only D06.01 insert_audit/statement_abort and D06.02 insert_audit_abort. No new module, COMMIT failure, pre-COMMIT crash, D06.03, long-run or full-family claim. Original evidence fingerprints are bound in B443 witness.

### B444/B445: durable Received and Started UPDATE abort

Both existing stages `durable_received_update_abort` and `durable_started_update_abort` first matched native Windows/Debian PASS, frozen ab9780cb, exact tested commit 5ffb436cfca73678cff8b9de8df394c77bbc7e47/tree 105ace3e8df55b45edbe5f1799866b5d2c828fc2. Fixed isolated SQLite BEFORE UPDATE OF status aborts only the target stage. Each source gets execution_failed/kernel_persistence_failed, persisted=false, unknown and the correct stage marker; independent cutpoint snapshot retains Sent for Received failure or Received for Started failure, one outbox, no terminal audit. The actual handler entered once on each platform, proving that lack of persistence is not proof of lack of execution. Another same-generation control completes; late receipt did not advance the faulted ledger. Removing the trigger and restarting only the owned isolated test kernel gives the same ID a single execution_failed/kernel_restarted_with_inflight_delivery unknown, without replay; an additional distinct control completes. Independent verification binds all eleven source blobs, native frozen binaries/wheels, four actual handler entries and corresponding raw CLI business receipts, final forensic ledger (4 audit, 0 live/outbox, integrity ok), Win19/Debian17 CLI per case and manifest/cutpoint fingerprints. Credit D04.01 before_update/statement_abort and D04.03 outcome=unknown for each phase. No assertion of complete live nonterminal receipt trace (D04.02), other cutpoints, known_not_executed, long-run, full-family qualification or current-mainline behavior. No new executable module.

### B446: startup refuses corrupt live status and JSON

Native Windows and Debian x64 first-run PASS for new `durable_live_corruption_refusal`, frozen ab9780cb, test revision 0d40ffd3215dc6a0b7609157d94571b03de0e62a/tree e45406f9bfd33c2384d80f0ca3a37f6108acb08d. In an isolated stopped fixture only, independently observed actual Started handler entry and one durable outbox row. Change one persisted live column at a time (status, JSON data), then ordinary boot rejects with CorruptLedgerRecord and exact message ID before recovery; each raw captured bad live row/outbox/no audit is unchanged before/after. Restore original values before each next step. Restored boot produces one unknown execution_failed recovery audit for the old ID, no repeat handler entry, and one fresh Completed. Independent proof matched ten source files, both pinned native artifacts, two actual handler entries, one fresh CLI receipt, two startup rejection logs, final forensic database copy with 2 audit/0 live/outbox/integrity ok, Win16/Debian12 CLI, raw manifest and results fingerprints. Count D11.01 live_status/live_json and D11.02 bad_live/boot only. No forged wire message, persistent outbox mutation, historical row, on-demand checker, actual media failure, or full-family/current-mainline claim.

### B447: startup refuses three corrupt persisted outbox columns

Existing `corrupt_outbox` extended to native Windows using the established owned-host termination helper and retained before/after state snapshots. Frozen ab9780cb; native Windows and Debian first-run PASS for exact source ca778a0cfee20e60b78f70951b193fe364566e60/tree 2423b0642a687a24e3f08c6c1b3b1b45cb5ca438. After actual Started and one persisted outbox, only the owned fixture host exits. Three separate offline corruption checks of the same existing row (invalid persisted frame JSON, priority, and delivery ID) each refuse normal boot with CorruptLedgerRecord and exact outbox row marker. Assertions keep the raw selected row unchanged by the rejected startup, and the separately saved before/after live/audit/outbox state agrees. The normal original row is restored after each check; subsequent boot resolves the old ID to one unknown execution_failed with no replay and allows a fresh Completed. Independent audit binds 10 sources, both native artifacts, three rejection logs and raw sampled values, two distinct actual execution entries, one fresh CLI receipt, final forensic ledger (2 audit, 0 live/outbox, integrity ok) and Win16/Debian12 CLI records. Only D11.01 outbox_frame/outbox_priority/outbox_delivery_id and D11.02 bad_outbox/boot. No malformed IPC transmission, index or history corruption, physical-media failure, full-family or latest-mainline claim. No new executable module.

### Batch 448: Re-index retained native source-disconnect queue drain (B219)

No product re-run or new executable module. Reassessed retained B219's exact Windows and Debian source tree `50054b0d0ad9d1147393f6bda9050628c053d59b`; original manifest/result fingerprints and eight source hashes match. The empty-boot fixture used an ordinary authorized detach of the source while a single Durable target body was held. The exact original test asserts one pending outbox before detachment and unchanged state across detach; original raw source-detach observation and native process exit event show the actual old PID exited while target route remained. Releasing the gate produced one matching worker entry/effect and one Completed audit, while the outer source CLI reported its separate execution_failed/unknown. Original result records zero global live/outbox after drain before fixture cleanup. Independent read-only query on a forensic copy of the original DB/WAL/SHM confirms two terminal audits, no live/outbox, and SQLite integrity OK; original three file hashes unchanged by inspection. Windows 26, Debian 14 recorded CLI calls. Only E06.03 boundary=source_disconnect/resource=kernel_queue (persistent business delivery queue), not SDK slots, hidden transport queue, repeated-round trend, load, whole-family or current master. Existing B219 run fingerprints are retained, no duplicate witness created.

- Windows source `6713168374b67beecfcd999c7e2fda87ed1f347c`; source CLI `a7026adb4fe2851d57e3b8066e86524d9988c201db3b849e192e0741b36799f9`; kernel log `891df2952bdc1ef78d00a3200dea0f811c432b40d50bfb196fb0a522dd050882`; client trace `3b48f04a7af7a619ccc1ee755dfc1a1b3399849f9b6a7af8a9e335409c1b10df`; WAL `155d6a0a276434eb502b99e721f4d18d255d479118ed7d2c0017d2f6bb4de30c`.
- Debian source `22ac3f9ede36925655e81dead9e75618b8c0c9fa`; source CLI `7ec4f2b2f723dcde5e5de047920e1c7df37ece635ba6805484873c0f42434f81`; kernel log `392da4546747839bcc810e5c4bdabbb3e41b8a7ac40f10afabe18665f2ca7bdd`; client trace `aacbf4cb7d62000a282a72e2c394fa9e069f98c59fbf42e68acf8b7bd7e0ed1d`; WAL `41843a2372a9066910a5f0520e4a03f979ee76489540549af2b10aa310908ddc`.

### B450: Original B38 EOF-before-process-exit trigger (J09.01)

the original B38 fixture source closes its own output stream, writes the same PID to a post-close marker, requests SDK shutdown and deliberately remains alive rather than initiating natural process exit. On both native hosts this marker and the two handler-entry PIDs match the attach result and actual same-generation rx_read EOF, cleanup_requested terminate_tree and child_exit_after_cleanup diagnostics. The original process is forcibly reaped (Windows exit code 1, Debian signal 9) after the cleanup request, with observed EOF-to-exit intervals 75.476 and 80.420 ms respectively; these are observations, not an SLA. The outstanding Started call's original ID reports target_domain_faulted/unknown citing IPC closed; the separate tail completes and its audit remains intact, the disposed route rejects and unrelated work succeeds. Nine exact sources, frozen artifacts, original fingerprints, 22/24 CLI rows and seven audit records per host are reverified. Credit only J09.01 ipc_eof_process_alive; no send-failure, exact wire timing, incomplete frame, stricter terminal-before-cleanup point or whole-family claim, and no repeat run. Original B405/B38 tested commits and raw fingerprints remain unchanged.

### B451: Original B76 new connections near drain deadline (K03.02)

B451 retrospective: the exact original drain observer invokes public_checks("near_budget", "new", new) after the 29-second monotonic gate and before the sample at 29.005 seconds. On each of both public listeners the source checks a distinct fresh accepted-socket identity, exact payload and replacement backend, then checks the preexisting old socket identity. The original result explicitly records near_budget fresh=new, preexisting=old, ports=2; both old streams then show actual EOF, with new traffic after retirement. Seven source blobs, both native candidate executable/wheel digests and unchanged original manifest/results fingerprints reconcile; 18/16 original CLI records and 8/6 matching durable topology audits show stable public bindings mapped to the replacement generation before and after retirement, and a forensic database copy reconciles integrity and zero live/outbox. Original DB/WAL/SHM hashes unchanged. This adds only new/at_limit in the same near-budget observational sense as the original preexisting/at_limit credit, not an exact 30.000-second connect, raw retained per-socket payload capture, simultaneous multi-port cutover, deadline guarantee, stress, new run or full-family acceptance. Original tests: Windows 8951b80a0dbef2223c12d9828295dda371b252e6, Debian 0bedc7fc27a71c5835392289cee5fd7c943a12d1, same tree 679c7900bae1165250249cc3857ddb46ffec90d1. Original B76 fingerprints retained.

### B452: SDK endpoint retirement across an isolated Kernel replacement (A05.01)

Native Windows and Debian x64 PASS on frozen ab9780cb. Ordinary owned SDK domain registered and responded to one business call, two OS transport objects actually present; no pending delivery when the isolated controller-owned Kernel is terminated with domain still attached. Old worker exit and retirement of both objects observed through native WaitNamedPipe metadata-only or /proc/net/unix namespace inspection before restarting. Same lab DB, fresh zero-domain boot, same explicit attach spec, four distinct opaque endpoint equality labels across both boots and a new real Completed call. Original audit retained; two durable receipts and final copied ledger integrity, live/outbox zero verified independently. 13 exact test-source hashes, native artifacts and 30 Windows/22 Debian CLI records; raw endpoint marker and key removed. Earlier two Windows functional passes had CRLF-transformed test files and are excluded; the final Windows replay uses exact repository blobs, not a changed test or repeated claimed qualification. No endpoint connection attempt to retired paths, credential use, graceful shutdown, claim of globally unique instance IDs across kernel boot, other SDK, whole family or current mainline. Test commit 249fcc0632e7aaa79f3cb494e6791d02de50a380, tree 0beba13884efdb25c92025240d0901da00671cd8. Original final evidence manifest/result fingerprints are recorded in the single B452 witness.

### B453: Python SDK result-slot reclamation after normal close (L03.03)

Native Windows and Debian x64 first matched PASS on frozen ab9780cb. Public Python SDK builds two owned and unconsumed result slots (one terminal observed, one durable Started); independent controller confirms real audit and live/outbox before normal shutdown. Both hosts observe 0/2/2/0 slots at baseline/before shutdown/on_close/after run_async returns, with public transport_closed false at on_close and true after cleanup. Release only the already-admitted ordinary peer business; the two exact peer executions both complete, outer request and both peer receipts/audits reconcile, source process exits and its route disappears. Unmatched receipt counter after cleanup was 0 Windows and 1 Debian, consistent with local close discarding owned slots, not lost authoritative business. Eight exact test source hashes, pinned artifacts, 26/20 CLI rows, three original audits, copied DB integrity and zero live/outbox independently verified. L03.03 after_close only for Python, not a pending waiter, genuine accidental EOF, all SDKs, repeated resource trend, process-wide memory, full family or current-mainline claim. Test 94398239b26729500fe17b55e90dfe1fefa62c8e, tree 01839031f0b2224db7bc8931fdb54a39f9c08d81. Original raw manifest/results fingerprints in B453 witness.


## B454: Native competing owners after isolated Kernel termination (D14.02)

First matched native Windows and Debian x64 PASS using the existing owner race module on frozen ab9780cb. Two real completed controls and one genuinely Started durable request with one outbox row before terminating the isolated original Kernel; actual old worker exited. A second owner during original service explicitly rejected. Two ordinary contenders launched before probing either control endpoint, first still alive after the second launched, original already exited. One control-ping winner, one explicit exclusive-owner refusal; this establishes overlapping process lifetimes, not simultaneous execution inside recovery. Prior completed audit payloads identical after recovery; the interrupted ID has one execution_failed/unknown terminal and one original entry, no replay, fresh winner request completed. Independent recheck of 12 exact Git blobs, pinned artifacts, 18/14 raw CLI rows, four actual worker entries and four forensic-copy audit rows, integrity ok/live and outbox zero. Original DB/WAL/SHM hashes preserved. Credit D14.02 only; no second in-recovery termination, independent recovery-internal trace D14.03, simultaneous lock acquisition, physical media fault or whole-family/current-mainline claim. Tested commit a182ff0c9e48f20fad91c2ecb097ee1d1a50a14d; tree a0db35cc6c06cbed2da7dbd9254e5f97eb50e023. Original Windows TerminateProcess/1 and Debian SIGKILL/-9 are distinct native exit mechanisms. Retained older Linux source-different results are not substituted for this matched evidence.

## B455: New control reaches the replacement instance (E05.03 new_control)

Independent retrospective verification of original B61, without rerunning or altering the product. Frozen ab9780cb on native Windows and Debian x64. All three original domains self-exited after an independently observed Started and one retained outbox entry. Each original route was absent before explicit detach and reattach; the replacement PID and instance differ (2→3, 4→5, 6→7). Each of three new ordinary controls has a distinct ID, one actual fresh entry, exact Completed payload and corresponding durable audit, while the old IDs end execution_failed/unknown and old effects remain unchanged. The two entries per domain are exactly original and fresh. The nine original test source hashes and fixed artifact hashes match; original Windows revision `9e918d38d8e6b3ab33dffee3ad7afc38e338ba07`, Debian `2b51ca4ab5a3b0f879a8ebab758facf5548df1ea`, same tree `c63bb60339bbc54f077ca4b03b6f25215b4e6b06`. Independent forensic copies of the original database yield six terminal audit rows, zero live/outbox and integrity OK on both hosts; original database/WAL/SHM and original manifest/results hashes unchanged. Raw CLI records 37/39, SHA-256 Windows `0dd48687d7da5ef4ddc421c2f2814f2fa044df6d4180b860fe4f6ab646ef59f4` and Debian `ee5a2524ba901ae7a718d5ed4313fa02d4429038dd3850cbc71c26498965b0c6`. Only the same-name new control variant is newly bound to B61; old work was Started rather than queued and the original asynchronous caller stdout was not retained independently. No claim for old_queued, all resources, whole family or current mainline.

## B456: Retire both owned transport endpoints after target fault (J09.03 remaining_started / endpoint)

Native Windows and Debian x64 first-run PASS on frozen ab9780cb and exact same test commit `93b9b992260faa39a4707ba8a3b57c07a1d98c6f`, tree `ec5201a8d3d1086a26f24f2d5267bfda76876327`. One ordinary SDK target registered and both assigned OS transport objects observed present during a real Started entry and one durable outbox row. The isolated target self-exits by gate, observed exact exit 37 and receive EOF. Both original OS transport objects retire (Windows WaitNamedPipe metadata query, Debian /proc/net/unix), without opening a retired connection, and the private temporary endpoint note is removed. The original message receives one execution_failed/target_domain_faulted/unknown terminal, matching audit, route disappears, unrelated peer completes. Independently verified eleven exact sources, native artifact digests, actual two entries and two terminal audit rows each, Windows 22/Debian 17 CLI records, and forensic copy integrity OK with zero live/outbox; original DB files unchanged. Only the endpoint resource variant for a Started obligation is credited; no not_delivered, send failure, open handle inventory, full resource cleanup, whole-family or current-mainline claim.

## B457: Transient target replacement with ordinary SDK sequence reuse (C12.02)

Native Windows and Debian x64 first-run PASS on frozen ab9780cb, exact test revision `ccf7edd5d9e7eb236348ed37487fc6da4c52bac3`, tree `517be3f41f601cc58496a9ed3afe852a90cf69fd`. One real Volatile and one real Ephemeral delivery separately reached Started with no persistent live/outbox/audit rows, then the explicit detach of the target ended each with execution_failed/target_domain_faulted/unknown. Both source and target reattached with distinct generations and PIDs; the normal first SDK sequence 2 recurred, with distinct logical and child IDs. New controls completed and their effects were the only two effects; four actual entries, 16 observed receipts and four durable outer audit records, no live/outbox or audit for the four transient inner IDs. Original DB physical fingerprints unchanged by independent forensic copy integrity check, zero live/outbox, nine source hashes and frozen artifacts verified, 110/81 CLI records. Only C12.02 target_replacement is credited; not Kernel restart, forced sequence injection, historical IDs deliberately reused, sustained memory trend, whole family or current mainline.


## B458: Transient deliveries across an isolated Kernel restart (C12.02)

Native Windows and Debian x64 frozen ab9780cb, first matched run. Volatile and Ephemeral each genuinely Started without durable inner live/outbox/audit; only owned isolated Kernel terminated and both old SDK processes exited. On new boot the durable outer request recovered once as execution_failed/kernel_restarted_with_inflight_delivery/unknown, with no terminal event observed for the disconnected transient inner request. Same-name explicit reattach and normal SDK seq 2 reuse, distinct logical and child IDs, only the two new controls complete and effect; four actual entries, two effects, 14 observed inner receipts and four outer audits, no inner audit. Twelve exact source blobs and frozen artifacts, 83/56 CLI records, forensic-copy integrity OK/zero live/outbox, original DB unchanged. Kernel restart only; no forced SDK sequence injection, intentional old ID reuse, graceful shutdown, sustained memory measurement, entire family or current mainline. Test commit `2ebed947aa1c1df26b7ac8256065bd3846d5f171`, tree `d9817eea840acb6393cf94875d4c8a51cda0dbe7`. The durable outer recovery status is not a claimed transient SDK terminal receipt; the original three inner stages were observed before losing that connection, while the fresh requests each had four stages. Exact native termination mechanisms differ (Windows TerminateProcess / Debian SIGKILL).


## B459: Linux process-exit ownership release through documented smoke boot (A09.03)

Native Debian x64 frozen ab9780cb only, documented --config --smoke-test registration-only process-exit path. Isolated original process registered ordinary worker0.echo/file/read, returned exit 0 after explicit smoke cleanup; registered owned PID observed exited. A fresh control host with different PID acquired the identical physical ledger (device/inode held) and explicitly reattached a different worker PID. One independently recorded fresh business entry and exact Completed payload/audit; no original business or historical rows before exit. Eight exact Git source hashes, fixed artifact hashes, eight CLI records, final forensic copy integrity OK and zero live/outbox; original DB/WAL/SHM unchanged. This is only Linux after-release successful process_exit; not a simultaneous contender, unclean exit, general headless normal shutdown or Drop with in-flight work, or Windows rerun, whole family or current mainline. Tested revision `d50af32ee02558169fd412b755c7beca5388dddf`, tree `d2bb37012057897bc5ce6f8ade5f7595ee27e751`. The frozen public help explicitly describes smoke boot as register and exit; the ordinary Unix headless loop is a separate entry path and not credited as a graceful shutdown. No claim about a process competing before release in this sample.

### B460: Native Windows one-object C4 permission denial and recovery (G06.02)

Frozen ab9780cb native Windows x64 only. The owned isolated C4 fixture creates three objects and reads the first successfully, then denies read-data on exactly that private file for its existing account; direct ordinary OS file read raises EACCES/13 (Python CRT has no winerror), real SDK read reports execution_failed/handler_exception with Permission denied, the independent neighbor still completes. Remove only the added explicit deny; the original access ACE bytes and inheritance protection compare equal to the baseline. The first object reads correctly again, index and all three byte digests unchanged. Independent verifier checks seven exact Git blobs and frozen artifacts, 18 CLI calls, all five actual business terminal audits, C4 indexed paths and object bytes, forensic SQLite integrity ok/live/outbox zero and unchanged original physical DB/WAL/SHM fingerprints. First fixture attempt failed on a winerror assumption/restore privilege, original access ACE bytes and read access independently restored (automatic-inheritance metadata changed); second failed shell module loading before mutation; neither run counted. The final case requires no privilege escalation. Only G06.02 permission_denied/failed and recovered/windows_x64; Linux already had distinct evidence. Not a full-volume, write denial, generic ACL metadata equality, system/production permissions, whole-family or current-mainline claim.

Tested revision `8edd26084833497300e623360243293bebc7061a` / tree `14f98bdb3364ebc35eec3c5743876765e90b788d`; Windows manifest/result SHA-256 `650e68e8debf05645345bbce01ebbbc0b910928bf3e9b6551b86c7d15284888a` / `10cb8beae658e0915887ca425b86b0538be968907302f70d294432c829d643d6`; raw witness/CLI `d03ae044379fe4c0a3637a279977ec2881ae817c215ed8eadc475099e296fea4` / `2dd7760fdc4b547ec9bb40e3a9d8138111093ca1e486f06a3e832f5dbd5d85e0`.


## B461: Native Linux guard admission positive control (J12.02)

Frozen ab9780cb native Debian x64 first exact-source PASS. The ordinary registered SDK worker is the actual session/group leader. A distinct live process with the frozen kernel executable belongs to the same session and another process group. Original pidfds were observed live before business; explicit detach removes the worker route, both pidfds become readable, and the session has no remaining running members. Unrelated peer calls complete before and after; three actual entries and three matching durable audit rows, 15 CLI records, seven exact source hashes and pinned artifacts independently reconciled; forensic SQLite integrity OK and zero live/outbox, original DB/WAL/SHM bytes unchanged. The case is Linux-only by the existing formal J12.02 plan, not a narrowed dual-platform requirement. The witness validator recognizes an explicit native-only plan when the variant itself has no platform axis; portable variants still require both native runs. Only success_control; no guard startup failure injection, internal readiness trace, forced exit, Windows, whole-family or current-mainline verdict.

Tested revision `65d32533296f3ec9fedeccbf0262e23a49f7941f`, tree `09377af1cf013daa0c743bec0ca3385cd6f9a6e4`. Debian manifest/result SHA-256 `0c6ec9e38e8c8943d09013bc883d1324eb23cc57c6e02de18e15d6b937fbe9dd` / `107c17c87e153844b2523661ad66edc75b568451d585c0f249387c101d76f378`; startup/cleanup/CLI `e83132af6ad35c0bebefeedb4fd0f328ea25bc3670a2f06d44485357ef640b0a` / `205b83a919a9266f1dac12fbecb81ea39ff7a0865b73579baee0b8ae7ee350f9` / `d35232ea4fab2fceaf7c0fb7437f2bdd1bae852db8a45e4f041483ba0f08ceb5`.


## B462: Committed durable admission at actual SDK observations (D01.03)

Frozen ab9780cb native Windows and Debian x64 final exact-source PASS. Independent read-only SQLite transactions inside the genuine Sent receipt callback and target handler entry both see one matching committed live row and one Deliver outbox row, with identical logical/child IDs and no terminal audit. The observed live statuses were Started/Started on Windows and Sent/Sent on Debian; these are observation timings, not fixed requirements for receipt or handler scheduling. The controller holds only the ordinary test effect until Sent/Received/Started and the committed Started row are witnessed, then releases it. Exactly one actual effect and four real lifecycle receipts; the inner and outer Durable calls each have one matching Completed audit. Independent verification: seven exact source blobs, fixed artifacts, 20/16 CLI records, forensic copy integrity OK and zero live/outbox, original DB/WAL/SHM hashes unchanged. Initial Debian test had a fixture readiness-response KeyError before business; fixed readiness probe and reran both exact final sources. Earlier runs excluded. Only D01.03 success_control; no precommit fault, submission-index visibility (D01.02), internal transaction ordering trace, exact phase, whole-family or mainline claim.

Tested revision `98268660146f8591df61d759833d2ab3a6bd96d2` / tree `60410ff56c699ae3531cffb3688f16e4b6aac2cd`. Windows manifest/result `15d2802746b8975657a2ace5665b09bc9dbe1844502a29249b57dad116030555` / `7b678e7af257293199d8800cb39290d2a6dedcce9e8cd49f272d7591d05aefd3`; Debian `06af769fee06e411491ca6090c1d5cf894737fc83c2babc43f10b7c3fd5cc76f` / `de9463c2e3ad597177bd405fe70ccc80c6db3910f252eae07c727b8f469f6b77`. Before-release and receipts SHA-256 Windows `b878482a4aa4239487bac6b1d1bdd536af2a56ed271b01e02104e20e68b1e375` / `76f94abf4e2ffa28564e767aca0e5d3755130128ef953fbf49ce2a60ff82d8cc`; Debian `40f0358c33275b7dae2a460bb6f04497e1115a0d1bd5df3ea8da941b5cf5c2fd` / `766a0a61e403e1f6262e814f3fddd2ae8ff1643e6e1d3771d1380a0d5672d0f6`.

## B463: Independent live observer of durable progress and terminal rollback (D10.02)

Frozen ab9780cb native Windows and Debian x64 first exact-source PASS. A separate ordinary SDK subscriber records real live observation callbacks while two isolated test-only SQLite statement aborts prevent durable Started and Completed publication respectively. The progress failure emits Sent, Received, ExecutionFailed; the terminal failure emits Sent, Received, Started, ExecutionFailed. Both match original CLI failure and precise diagnostic, no uncommitted success observation; one actual handler entry per failed call, durable prior statuses Received and Started with matching outbox and no terminal audit, unchanged after fresh successful control calls. Three normal business controls complete; 19 live observations with zero reported drops, five actual entries, four successful audits including subscriber setup, two retained failed live/outbox records checked independently in copied DB with integrity OK and original physical hashes unchanged. Nine exact source blobs and fixed artifacts, 15/13 CLI rows. Only D10.02 progress/no and terminal/no; no restart recovery, failed COMMIT rather than statement abort, other failure types or whole-family/current-mainline verdict.

Tested revision `d33c07d713ba9704aaa99ab3fbaec0c4b06db357`, tree `de0865dbe25826ca69e777c12e52b6b9e1edebc2`.

windows manifest/result SHA-256 `f8aea2ba54efe78a43ee6946cc0dc7210b33c015eb21e736d6319aaf888386ac` / `189943ae27a8d6329193dc0ecbce59ce4b5c7e22d52b3fa4ec7295cc08af54c7`; actual live stream/progress/terminal witness `329ea31ba14ac6ff9af3bb525ac1db2301d3eca5eab41423372f28b6e8e11046` / `6835c9a41350c59f495d600aa94d1866fc1384a2b71d27ad8118e19e8a2d6b1f` / `d8767c6138ca5661cc3c38af0d80873fdd6838f62f989f21c3791e3c38d71f02`.

linux manifest/result SHA-256 `c5b6ea4106ca8dc386b62e6ba760682168f2bc72ee10458bed15f83221948e97` / `a3dd3b9872039842f250724cfeec9392acd4c1bd3a6dc46f09156d0858df15dd`; actual live stream/progress/terminal witness `b070487f63168fc72fedcd65cce796616275f70f31e6b2a047fe69a9b62c0302` / `de29c6e12b62496997354d59376382b199a741b1758bfc75aeaa7f8c62bd8d04` / `f58af8837048169fe7068ecca355776fe6e0d3417aa470e612ae2fbb7444a81e`.

## B464: Actual SDK submission before ID, local timeout and cancellation (L02.01)

Frozen ab9780cb native Windows and Debian x64 matching exact-source PASS. Two independent ordinary Python SDK sends with the original bytes forwarded unchanged and observed successful write, held by an isolated main SQLite writer transaction. For one the real SDK send timeout .4 s occurs, for the other an active send wait is cancelled after its actual write. At each local decision zero receipts/known IDs, zero live/outbox and target entries, independent competing writer SQLITE_BUSY; local pending/result/orphan counts 0/0/0 before, 0/0/1 after. Release the isolated lock; each original sequence obtains four genuine callbacks and one matching Completed terminal/result via the subsequently known ID and one actual target execution, local slots return to zero, no retry. Two independent control calls and ready call complete, five matching audits and integrity OK/zero live/outbox on copied DB, original physical files unchanged. Nine exact source hashes, pinned artifacts, 20/17 CLI records. Windows initial CLI argument digest typo failed before execution, excluded; corrected exact pinned digest passed on first business run. Only L02.01 timeout/cancel submitted_no_id, no pre-submit/after-terminal or explicit SDK submitted classification, internal admission cutpoint, cross-SDK or entire family/current-mainline verdict.

Tested revision `614f44e173658b0bb182fe66389ced5444dc02c9`, tree `a7097c2ef7bfe7b84e77fec3e2ac79060e8b8ef5`.

windows manifest/result SHA-256 `d0b6e6107c7ea1ce161ce1f87d7293b9cf2864a20042844967cef9e6e0132384` / `8122d21feb912ff39da8bdbb4b193b593259296d59352e82bc1ff035a2df266c`; timeout/cancel/done witness `d44321fde9276f69a2dccf0a6e6a0b0656db9dfe53ac718ce64bca9559f06d0c` / `fe0b79db054f65ef94f8fc053a978996f2cf954c45f22b1927a32ee8b27f7e08` / `465c3409a207b17510e541ae573cd543b9e1d81f382e7388310efa3e81936887`.

linux manifest/result SHA-256 `e56dce0959684c5f770518739e58fa622e93d530d0090718b059bbeacb6fb1f4` / `b2a3783c35e1b56474963877173d6a42d730238f4f910582b37286c35e65a2e3`; timeout/cancel/done witness `b2c991c74312d8f52114d7672ea8733b978d9f985b845132a7930b887d2b2513` / `097d39bdb9a3dc41eb6a6e9d2b3a5d9c0e0ba31969dbb8c3547d2d1ecf3e7a44` / `e1a5a811f02296860d76bb85068325dc3f4025b23b1f45882bc7ce6e169e2fa9`.

## B465: Retrospective unreachable client during persistence failure (D10.03)

B465 retrospective independent reconciliation of the retained B170 native runs only. The original source's actual detach, route withdrawal and same-PID child exit precede the exact-ID audit INSERT abort and target release. The ordinary target effect occurred once. While the targeted persistence fault was still armed the independent public Observer query reported Sent/Received/Started/ExecutionFailed with the exact unpersisted kernel_persistence_failed diagnostic; original source unreachable, separate outer source.begin failure is not the inner terminal. After removing the fault and restarting, one distinct durable execution_failed/unknown audit was created, not the in-memory diagnostic, no automatic replay. Fresh real target control completed. Twelve exact source blobs, fixed original artifacts, unchanged original run fingerprints, 27/24 CLI rows, two target entry/effect pairs, four matching audits each and copied DB integrity OK, zero live/outbox, original physical files unchanged. D10.03 still_failed/unreachable is limited to the particular failed write, not full DB outage, observer subscription, actual COMMIT fault, or new run. No duplicate run fingerprints.

The original B170 indexed Windows revision `7fc968c3001526faca398657fb8b3bbe66b724d7` and Debian revision `0aeed9e84eff710986a2c8bf90a9a8acc2c704d3` share tree `9e9ff64cc9d6c17e3878b9731b4c03c9cdc1fc29`.

windows original manifest/result SHA-256 `fc8539ed6671e036e2dfe0b707cf6babb2c0325684a9dddaa9adcecd32d6a825` / `d363fb3aab1055fe6da0861517ee3458b8c98de89824d5c919cf4cd0f108bac9`; original fault witness/observer query `6ef5f1359261443d2cf9b1f2400135906d31324a820a695fe8337560b09f0f16` / `f0b02f53054b03baa947ccc8a9a96998f3e34507cdf047f2b41124d88a25a16f`.

linux original manifest/result SHA-256 `4c036245302ff9decddfd8a7ac3dff0c01c2c66777cff3394e37497130d0e2fc` / `e7989b072352d1ddd4f43bfe28dea2fb6d0f8329342681b22553e4bf9dc3b3cb`; original fault witness/observer query `720c61857f4804199bcf7817a3c2527b7ec7991322354f6cf41562b92d6beee2` / `6eb35567b2be0e6614cc3410f5d6dc2d9b9372c0f22a042eadeeae0b056baa96`.

## B466: Ordinary new SDK request while an orphan association is retained (L04.02)

Frozen ab9780cb native Windows and Debian x64 first exact-source PASS. Two distinct ordinary SDK sends on one live source, original bytes forwarded unchanged and actual successful writes recorded. Under isolated main database writer lock the first actual send's local wait is cancelled, retaining one orphan association; the second actual send starts before the lock is released, so one orphan and one new pending association coexist with zero receipts, result slots, live/outbox and target entries. Independent competing writer returns SQLITE_BUSY. Release the lock; the two original sequences each yield four genuine callbacks, distinct IDs, actual public new send returns its own new ID and both waits recover the corresponding exact payload, each target executes once. No repeat, unmatched receipt or orphan drop; local slots return to zero. Two independent controls and ready call complete, five matching audits, copied DB integrity ok/zero live/outbox and original physical files unchanged. Nine exact source hashes, pinned artifacts, 20/16 CLI records. L04.02 pending and orphan versus new_request association at ordinary overlap only; not saturation, capacity-bound proof, dropped diagnostic, full family or current mainline.

Tested revision `93b3770ee4b4eacbb80f97b7717bf0308903d741`, tree `17c49b114c997d5add2897c54b9f8b292fec2ce4`.

windows manifest/result SHA-256 `0951311948aa2b2d2202ceb9559c2403c2e6abf4fc4830a71454a80a66d25a4f` / `47b26e8ed0623e3a8545f2b11db2562d2314aadfcab556cc8cff4bfa9e3823e6`; independent overlap and completed witness `c95ca9f2be39927847bfb0359857c311f1c02c1310c5d309edcbf3828bdb7379` / `3047868cffe984ac7dd3ea57e4aa4d82d18da6099a8fb53549c864609abbe93a`.

linux manifest/result SHA-256 `328a42ee96d150a21aed1197ec850c37a398936c25f528386be1dffca1e7f221` / `8f150093cd23fa3f4c002e14a8b6c8641367f3838e79574532fa73408cdc2626`; independent overlap and completed witness `217e25b026bb19b0b0c60e4882534e9745a59858885b20c0b65fd681cb683286` / `158c6af756c2b796fa0c6dab9b4e5751d315893de22f331e882f098f174c28bf`.

## B467: Retrospective genuine late initial SDK receipt (L04.01)

Reverified the original B464 native Windows and Debian frozen ab9780cb records using the original independent verifier on both hosts. Each actual normal SDK write had no initial callback or known ID when local timeout/cancel ended the send wait and left an orphan; no admission/live/outbox/target entry at that isolated writer cut. After release the first genuine Sent callback belongs to the original sequence (all four callbacks have the same child/logical IDs), actual wait_result returns the original completed payload, each handler executes once, and the local pending/result/orphan slots clear. Nine exact source blobs and pinned artifacts, 20/17 CLI records, eight callbacks and five audit outcomes per platform, copied SQLite integrity OK with unchanged original physical files. Original manifest/result and cutpoint fingerprints are unchanged and listed in B464. L04.01 late_initial only; not orphan capacity, unmatched or malformed input, dropped diagnostics, full-family or latest-mainline qualification. No new business run, no duplicate fingerprint.

## B468: Actual small C4 reference transport units (G08.02)

Frozen ab9780cb native Windows/Debian x64 first actual business run PASS. For one ordinary 1024-byte C4 object transfer, the source observer preserves and records the actual successful SDK write including newline; the target observer returns every genuine read unchanged and reconstructs the actual complete Deliver line at the receiving endpoint. Both natives 207-byte Send and 474-byte Deliver, not the 1024-byte file contents; exact reference owner/path, original sequence, child/logical IDs and persisted same delivery agree with actual receiver digest and completed result. Separate 23-byte same-path local control remains distinct. Eight exact source blob hashes, pinned artifacts, 23/17 CLI records, four matching audit outcomes, both physical objects, copied DB integrity OK/zero live/outbox with original physical hashes unchanged. Debian initial preflight rejected a mistyped artifact hash before business; corrected exact pinned artifact first business run PASS. Only G08.02 small/wire_metadata/small for the two measured complete business units, not full IPC accounting, aggregate transport cost, large payload, pressure, throughput or full-family/current-mainline acceptance. Existing B433 digest variant is not counted again.

Tested revision `c89a717849510768111a27f85850d5c248e1029a`, tree `87580e9a90849c4dd6b14b50dcdfae65a16aab78`.

windows manifest/result SHA-256 `379c8fe53e13304b14207a4450b238685c29e30e96b7ca1b69e7a412309abd05` / `8862582bd26e49298ee342d2490075780c51472ef62975d97358b0ba4a55d802`; actual send/deliver SHA-256 `6e0f04b2263a696aad58764a081b38b658284692e7f101b12be0172785495e44` / `9a628daa1270f2b94e9bc0828051b46f887243ff65614dc8b8741ed3be9cf918`; gate witness `5588799aa739df5cd80830fde49fb6895451174e2ca5376c881046c2fb558553`.

linux manifest/result SHA-256 `c12812b4407f113670e92dde4f506bdcc5fe68e3a6e31f3c61c5f9d04f872232` / `b283d90f9e43654cb7865eb1fe2fcde82b746839d098b71505c2bb759a7e2ae2`; actual send/deliver SHA-256 `6e0f04b2263a696aad58764a081b38b658284692e7f101b12be0172785495e44` / `66aec85eed40ce58ef24c8d21541df15248d8e271f16c9eb8de93aea0d068799`; gate witness `fe285ddef9b633d6caf8821acdfcbb4d0d9d037ce160bf7423b1aa153956527b`.

## B469: Actual declared large C4 reference transport units (G08.02)

Frozen ab9780cb native Windows/Debian x64 first exact-source business run PASS. A single declared 256 MiB ordinary object, streamed in 256 KiB blocks. The source actual successful SDK write and receiving endpoint actual complete newline-terminated Deliver (every original read returned unchanged) are 207 and 474 bytes on both natives, the same byte lengths as the separately measured small case B468; source/reference owner and path only, no inline object bytes. Sequence, child and logical IDs, actual receiving domain SHA-256 and same-path 23-byte distinct receiver object, persisted delivery at Started, four terminal audits and physical object bytes reconcile. Nine exact source blobs, pinned artifacts, 23/15 CLI records, copied SQLite integrity OK, zero live/outbox and original physical DB hashes unchanged. Only G08.02 large/wire_metadata/declared_large for measured two business units, not aggregate IPC accounting, 1 GiB, throughput, disk pressure, B436 receiver_digest again, full-family or current-mainline acceptance.

Tested revision `85bc21b20890cc7eb4715ed62c17091bc9e9116d`, tree `df949746efba173b94e8c6fd4fcd59d64ce15b98`.

windows manifest/result SHA-256 `addd9919ec40a084c00312fd14b839bba3ccce30cbe21d695ab8b3ee31946b44` / `ee17d5edba47f70d62f7e69065bd9481ba663ebad429c368a33eb620574dfb93`; actual send/deliver SHA-256 `0dcdddf38ec4f56b5125893dbbeb155b4cee9ea5cc9a5e711b8959b31528551f` / `cd8a93a2473d542d3b6743b9ed973afde720f771b2bef1fa75a155b641eb18df`; gate witness `a624ed7e2c581896399e8dd9c6327c1e73e2e71b10c040a10fa67a31f5c8f6ce`.

linux manifest/result SHA-256 `01ee2be09f2d7ffd7e3a0d946e5c97c8a5c902915df9e8980624482092cd3852` / `261f8c8bb6deaba92af53028ca87268241f5964b43b909a2cb6a0e709fe62153`; actual send/deliver SHA-256 `0dcdddf38ec4f56b5125893dbbeb155b4cee9ea5cc9a5e711b8959b31528551f` / `2ea233ba01733ef974360ab870b10c64c274d460dced3de1511d9be32c35096f`; gate witness `2fafa924d5416c2331678cf37d522330e0c9374c61fcd4c1f869f5107abf7c70`.

## B470: Committed Received and Started at actual sender receipt callbacks (D04.02)

Frozen ab9780cb native Windows/Debian x64 matching exact final source PASS. One actual ordinary SDK target sends Received normally; its own genuine Started write is held before any bytes are forwarded. At the original sender's actual Received receipt callback an independent read-only transaction sees exactly Received, one matching durable delivery/outbox and no audit; controller confirms the same phase, no target entry/effect or actual Started write, then releases only the owned gate. Actual unchanged Started write and source Started callback follow; the independent callback transaction sees exactly Started, same logical/child ID and one delivery, no audit. Real target entry may see Received or Started; it is not proof of committed Started. Hold owned effect gate through both callbacks, release for one actual effect, matching Completed and two audits. First source revision's Debian fixture incorrectly required target entry to see Started; original evidence retained, corrected oracle requires the sender callback, both natives exact final PASS. Seven exact sources, pinned artifacts, 21/14 CLI, four callbacks, two audits and copied DB integrity OK/zero live/outbox, original physical DB hashes unchanged. Only D04.02 Received/yes and Started/yes at actual receipt observation with deterministic gates, not a measured internal pre-COMMIT cutpoint, failed-store cases, whole family or latest-mainline verdict.

Tested revision `fe98afa2e4121fe546a17cb022e319c8b0b91484`, tree `dece94b7ba386171fcbd92803a9f1f0a31d87d8b`.

windows manifest/result SHA-256 `61f076e36536bc49d2036300ca18e5356d1c2cb8929c7af901c5f7ecf21ccea6` / `57cfb197821c1a8f51a5b6272daf86ad52182fea9a9437bf85edc7e18710c2e6`; Received/Started cut and actual receipt trace `44b025843b2ce2e1fa215a9a2b4b5125b1238811175f3e7a47306d087988d52f` / `115e94da9557ac739bc133ae69f52cdb9fb32ac1f554e5eb355f80957a8a6428` / `59276671ba6c98aa5fa8f5cfe83993da390c61f6f13b278a23c98d123dd43bce`.

linux manifest/result SHA-256 `106a84465ba538cccef5d277f9d3c22b31f9785b5bb42416e15781951b4bc4b7` / `170898f83ac0999438f5a699592867fcf35733aaa46ac05cab75ba714aa3bb2f`; Received/Started cut and actual receipt trace `925e7534c7932d9734561756063e6c101a62c8b77bb6176faedecfa3f8e04f84` / `79f9c52403ce4c3db4de41f2cb9ddb538ed6b7a40e29743d3af70a412d214caf` / `add24fa2c4e04468c7c438892eb4014a735b11a9b78b6b63a3967b2e57492c41`.

## B471: Aborted Received and Started writes at actual original sender receipt callbacks (D04.02)

Frozen ab9780cb native Windows/Debian x64 final exact-source PASS. Two actual ordinary SDK calls receive failure on isolated SQLite BEFORE UPDATE trigger aborts of Received/Started. Original sender callbacks respectively Sent→ExecutionFailed and Sent→Received→ExecutionFailed, actual wait_result raises matching DomainRequestError, no uncommitted stage callback. At failure callback an independent read-only transaction sees retained Sent/Received respectively, matching normal durable Deliver and no audit. Both handlers actually entered once, three normal same-generation controls complete, failure rows unchanged, no restart/replay assertion. First both runs caught an incorrect fixture expectation for wait_result (it raises on failure); corrected fixture both PASS, Windows rerun with exact Git bytes after archive CRLF mismatch; original records retained. Nine exact source blobs, pinned artifacts, 23/18 CLI, 17 callbacks, five entries, eight successful outer/control audits, two retained live/outbox rows, copied DB integrity OK and original physical DB unchanged. Only D04.02 received/no and started/no at actual sender callback, not a COMMIT failure, D10 independent observer, recovery, whole family or current-mainline verdict.

Tested revision `444f2ba721e9ae6c0caae0b4e68b374ec05b0f6e`, tree `7379fafd6bce6978bfd55105e0eda70934566b07`.

windows manifest/result SHA-256 `7df2707ada56cde4a42352580f67c384de4cd19de3d114c0c63b5d4461f01dd2` / `d1055140f9c967d8818ddb9051cc470b57732716ad9224f72663f542dd0c907d`; Received/Started failure cuts and actual receipt trace `1bc00c9ed113683c30bfb21bf48be3b1bcb8ee026c310edee47e5419275b9f22` / `c69eb17e4ff33fad854ed8e0bb6ceaf36eb2e708b3b934285028076eec865842` / `496188b1b67f774e01cbe364722b7e5dea91582b59b6dfc178365f496dfa323b`.

linux manifest/result SHA-256 `792958d3870ec0c55104a49d11a9b6f5b0d06300f32efb8930cd396bea939085` / `48a63cda13a93b2622bb7680c5baae976e35355876f6495378aaa7ae3574420a`; Received/Started failure cuts and actual receipt trace `1b601c7078e21a655f91237ec47e04effa38bd913594c5c64164d70137bb0d27` / `ccb7733ab906da2cb9f6819685152f87934f95f54ec52df80a6fa836f1276c6e` / `6ee48ea943ec9db2c7f1fc3377b7ec4f478391f2df98da5829ca3d30e8c6f948`.

## B472: Repeated successful normal traffic after drain (E10.03, retained B171)

B472 retrospective: exact retained B171 native Windows/Debian evidence for E10.03 repeated/normal_workload. No new traffic. After 300 warmup, three separate ordinary mixed-policy epochs of 1800 each completed under the same fixture; three recorded drain checkpoints at 2100/3900/5700 inner completions each zero live/outbox. All 5700 unique child IDs, original sent, handler and terminal records match on each native with 1900 durable audit rows and four successful ordinary outer calls. Independent forensic DB integrity OK, zero final live/outbox and original physical DB hashes unchanged. Six Git source hashes match both original manifests, pinned artifacts including original Debian wheel, 15 CLI each; original manifest/result fingerprints unchanged. Only repeatable normal traffic after drain for these observed epochs, no new pressure, recovery, throughput, temporary-spool or whole-family/current-mainline verdict.

Original tested revision `85f768865035bf8ad5c9a1b4dbb691771c789a5c`, tree `fca7b0dc44ea4ac0edbbbd8dc98c199bf631f517`; same B171 record, not a duplicate run pair.

windows manifest/result SHA-256 `8e08d51821faa477d378300a17cdc9fdca7cb81d2e22046fea21903b67aefb99` / `a2897441dfa7ba85e367b9662c9c05a06734e487d044db0c2003a0ae382490a0`; recorded drain, source, worker and terminal trace fingerprints `06d3a3616b4275b37b2289e0a004533da38de23d9a77165441a66c8996b60e49` / `1a9d79e89fc95d5662a82a37cb4659e16e691758a9c2c6ea10af0016ddf40664` / `1a9d79e89fc95d5662a82a37cb4659e16e691758a9c2c6ea10af0016ddf40664` / `ebe2a1875966326560c630e2ef9aeffcd440d909e108f603de7ae7d4cd8f250d`.

linux manifest/result SHA-256 `5820e5402df2a96ba20a3ebaa03965d9685ef289e835b628280841b5e3b5f8d9` / `eacb96f5cea2fa1efa27f0753dba0ff116baa698c9db92344d0d1391f9face2e`; recorded drain, source, worker and terminal trace fingerprints `524545924816355ac74e9b5ec865b2a2c8791cbb1963cee3f1f8d59910796be7` / `e55aa61985ff7368414b223a71ef18426b46fcea0c037fca2c66433ff0cf712d` / `e55aa61985ff7368414b223a71ef18426b46fcea0c037fca2c66433ff0cf712d` / `e66721f6b8acfd4070de9ccb32bda3ff270b2973dc4c224116a15cf6774e58ec`.

## B473: Actual retained history payload bytes at ordinary drains (E10.04)

Frozen ab9780cb native Windows/Debian x64 first exact-source PASS. Three ordinary six-message mixed-policy rounds: six Durable child calls and three outer Durable calls retained, twelve Volatile/Ephemeral child calls absent from audit. Independent expected compact UTF-8 JSON data from submitted labels/outer count equals exact audit data bytes at each drain: 49,128,229 with 3,6,9 records; zero live/outbox. At both natives dbstat reports one audit table page (4096 allocated bytes) at all three drains; record payload byte count within it grows 719,1469,2241. Payload and allocated bytes are distinct; not aggregate DB/WAL or index size and no inference about temporary spill/other resources. Actual source, handler, result traces reconcile 18 unique child IDs, three outer CLI calls and nine audits, six exact Git sources, pinned artifacts, 18/14 CLI, forensic DB integrity OK and original physical hashes unchanged. Only E10.04 expected_history/bytes for measured legitimate history content and contextual audit page allocation, not temporary_residue, repeated load, pressure, full-family or latest-mainline verdict.

Tested revision `6f428dcc29f0aec75786b0f3b7fee3d0a0ce03c2`, tree `d5151dc294310f9bd890475bf4e1edfd35650c7e`.

windows manifest/result SHA-256 `5c4437f575d449780e867de8d7c6f6b0153e9d61549618386d8971eb0d1be3de` / `0f08a3495dd4f02fc77bced60eab1ddaf430ae071c849d211ecdebf54ae7e1b2`; independent cut, source, worker, terminal traces `537f54cb9c347f4cab3b99894ed9159c7f1b9aeb8150f2495d55fafab32091fb` / `d7480e47740b81d55c5638e919bb6f76c7737c3cd686c7adace3ff342928f6f5` / `d7480e47740b81d55c5638e919bb6f76c7737c3cd686c7adace3ff342928f6f5` / `6442ab40097e83af462119509c93573a9f53fdd6957e6d726d522db0677bd2a3`.

linux manifest/result SHA-256 `4a7f0a33ba0c9d075bae60a05f2ad9482f6b66cc76b4a84801538da6df347df5` / `eeb1f73a4d04e3e3fafc130a2956fc81759ca9c1c4b2dccc191a53c42b93a437`; independent cut, source, worker, terminal traces `08d2f674c939cecc9f20e6511b2b6aa2801167c00d77a830ae2ad278fc67cf0f` / `05937062b2b2649a1a127ef2627f3410d5a7738e080bb37655a0d433ab2bb972` / `05937062b2b2649a1a127ef2627f3410d5a7738e080bb37655a0d433ab2bb972` / `b987262f78d4447448e7673d2534b7e89aef523971fcb74713c19d706fc4f10a`.

## B474: Normal Python SDK shutdown with an actual known-ID waiter (L05.03; negative evidence)

Frozen ab9780cb native Windows/Debian x64 exact-source FAIL at the specific
known-ID normal-close oracle. An ordinary Python send returned a real ID; its
unbounded wait_result task entered after Sent/Received/Started. The target's
one actual business entry was gated, with one Started row, one original
Durable outbox row and no terminal audit. Normal public SDK shutdown ran the
on_close callback and run_async returned, but both hosts still had one result
slot and a pending waiter after a separate two-second observation interval
(Windows 2.008395s; Debian 2.001255s). The application did not cancel the waiter during
observation. The actual wait ended as asyncio.CancelledError only on ordinary
asyncio.run teardown, not an SDK transport_closed outcome. This is a bounded
observation, not a claim of an infinite hang or contractual two-second SLA.
After confirming source process and route exit, the controller verified the
same peer Started/outbox and no effect/audit, then released the gate. Exactly
one original peer Completed, and an independent fresh target call completed.
The three authoritative audit rows and target effect traces agree on both
hosts. Independent recheck of ten exact Git source blobs, pinned frozen
artifacts, 18/13 CLI records, actual snapshots and forensic-copy SQLite
integrity OK/live and outbox zero; original physical database hashes unchanged.
This concerns frozen SDK local waiter completion, not an incorrect business
result, lost peer work, mainline behavior, or whole-family qualification. No
passing L05.03 witness is added. Node B408 is separate negative evidence.

Test revision 83b56d0945c00f07adf42bef99edf14f5e8b7182 / tree
9e6a9993abac427347865842a1dd7092a5b30649.

| Native host | manifest.json SHA-256 | results.jsonl SHA-256 | close-observation.json SHA-256 | peer-authority.json SHA-256 |
|---|---|---|---|---|
| Windows x64 | `ed54b2512bbd40bac839b7d91c923431b93ee6c9ec5586c423b18fd03c52536c` | `05446c922077963d868638e6049f5cef9aaaaefa4cb40da039421fbb2fa77fec` | `b9133a7464a2da39a576fb37173e4624bd92d7054d381b18d0cc959ab2deb0ae` | `ca236a0dfc797d171fcd9961a97a196e599c8b05bce90dbeaf6be52c12e7d259` |
| Debian x64 | `260b72ac6759762bb05963c2f6b7095006d0fe46e8f76771b59e360b6058e6ee` | `2d3603977426fe74811fb0d715d362babc9a5c2f2891a7bf084c7d667730be71` | `7e209c16af3a5991614238e54e4b9a3fba3c156847841c7894a5255858564bba` | `90c0ab408778522595430078fd8e2dd192597cc0789574555ddbdb95243bc923` |

## B475: Overlapping same-source cursor queries (E08.03)

Frozen ab9780cb native Windows and Debian x64 exact-source PASS. One real SDK domain creates twelve ordinary storage records, then two concurrent reader coroutines independently request three two-row cursor pages per category. All six successful ephemeral query receipts have distinct sequence/message IDs; on both hosts five pairs have overlapping actual SDK request intervals and completion order alpha0/beta0/alpha1/beta1/alpha2/beta2. Both cursors yield their six expected rows exactly once and separately, matched by record IDs, values and insert IDs against forensic copied SQLite. Each host has one matching Durable outer call, no persistent ephemeral query audit, zero live/outbox and integrity OK. Seven exact Git sources, pinned artifacts and nine CLI records per host; original DB hashes unchanged. First dual-native run had incorrect fixture expectation of durable StorageQuery audit; actual policy was ephemeral and both results were already correct. Corrected exact-source run PASS. E08.03 allowed same-source serialization bounded client requests and observed completion order only, not a proof of SQL execution serialization or parallelism, latency SLA, unrelated-domain availability, pressure or full-family/current-mainline qualification.

Test revision `9d56bf51f04c7ef4a3dd348abd39814656b4db85` / tree `f8e15c4665212a78635cb49bf1ba0cfa478f1c0b`.

| Native host | manifest.json SHA-256 | results.jsonl SHA-256 | same-source-pages.jsonl SHA-256 |
|---|---|---|---|
| Windows x64 | `e2757ad6e520d129238a81b63cd2f22db6922194225576fd9fe6e7aecad01411` | `5d5d6a4b80d19ed3a0b0fa7a39b255e2800b48e4b59a1855e5e928d428b4b7f4` | `5e32cdb05442e0b734c9821591d0e0f260bcdda92d80532ef798823823c16bdd` |
| Debian x64 | `c532cdbefdaac13f80243ff64e44570839136d7cbbedd41e1b07d5271f93088e` | `0e668e6160809a4f410799ba5451ed7e732f0396115043685d248b502b12bd5a` | `af66572b9bbc6699d65cf59577668541eaa30c8e8bab5cf04032c2bd65db4c77` |

## B476: Retrospective original audit preservation during competing-owner recovery (D14.03)

B476 retrospective: explicitly reverified the original B454 pre-termination two completed audit rows against the after-recovery audit snapshot and forensic SQLite copy, on the same frozen native Windows/Debian evidence. Each original message ID retains exactly one completed row with the exact target/status/raw stored JSON data; the original outer CLI receipts agree. Both prior rows match byte-equivalent canonical row encodings before/after, while the separately identified interrupted row has one unknown failure and the fresh control completes. Original 12 Git sources, pinned artifacts, 18/14 CLI records and four actual entries, winner/loser evidence and original manifests/results reproduced by the read-only verifier; copied DB integrity OK, zero live/outbox, all original physical and raw evidence hashes unchanged. This adds only D14.03 original_audit, not independent internal recovery trace or OS owner-lock proof, no new run, no duplicate run fingerprints.

Original test `a182ff0c9e48f20fad91c2ecb097ee1d1a50a14d` / tree `a0db35cc6c06cbed2da7dbd9254e5f97eb50e023`.

| Native host | before-owner-exit.json SHA-256 | winner-authority.json SHA-256 | Two original canonical audit-row hashes |
|---|---|---|---|
| Windows x64 | `16faa6065396c3113545673639b878e958c0ba43d5b14a7bc5e1cf45bbee7a7a` | `18e5f8df16e42825574424ef6f76bc2f3ab9e94fa4a422686cff56d93825ba1a` | `d1da4f3d028828233e1d9f03ff4b788aea719fdae78ed52714a1d21dbcee0d50`, `b49986f756f0d7ff4df8121f09f928372a4b7e41e20a64401aebb3227751a9d3` |
| Debian x64 | `07576f4e01d168da0ef8af28ff026a74772abac4ef9e038bdd6b9ed1d3263812` | `b182b392c2ff83632dded49137b76311b8c022023bf49a8adfe98d4db834859d` | `c83e75083401a391671dbe090392639c6f7d4b9732014656cf0a499dfecbef20`, `78416bca7a58accd3aae243095bf23f4f117cf919cd3a242152345c81d3f6710` |

## B477: Ordinary competing CLI connection and fresh authorized query (K07.02)

Frozen ab9780cb native Windows and Debian x64 exact-source PASS for ordinary authorized control connection serialization. One ordinary CLI update enters the real candidate startup gate and stays pending while another independent, read-only CLI list is launched. Both actual second clients remain pending with zero stdout across the declared observation window (Windows 2.005378 s, Debian 2.000643 s); old PID alive, gate still closed. After explicit release the first update succeeds, the second exits 1 with no successful reply (Windows NotFound/os error 2, Debian ConnectionReset/104; not an assertion of the documented Windows ERROR_PIPE_BUSY code or an immediate refusal). A fresh authorized query successfully lists the new PID, same route, and a new ordinary business control completes. Old/new distinct actual entries, effects, IDs, receipts and exactly two durable audit rows agree. Eight exact Git sources, pinned artifacts, 18/15 raw CLI, forensic-copy integrity OK, zero live/outbox, originals unchanged. Initial dual run failed before the actual contention oracle due to fixture calling before registration; exact corrected source waits for documented ready route. Only K07.02 first_active, second_competing and reconnect_after_release for this single control channel; not concurrent business probing, multi-channel or raw socket behavior, guarantee of immediate rejection/specific code, J07.02, pressure, whole-family or current-mainline qualification.

Test `df48167b67bbb80da7ceba359678c5cb91a4eb1d`, tree `bc8e3eaf9e5d9dfbd75d7add812a1e3966191109`.
- Windows: manifest `028ed11e86b6e9d9ced3604d98c94fc08c4829b6846c6e314596520428918bc9`, results `fe42271160a2011de4f54ff381a3f51676764aa8440934633f52b35572fbece0`, actual contention checkpoint `86bd76c3c3342a096799ff5cccb7cb0017ad1e872c5b9fd9889d48b09ada84e1`, after-release checkpoint `b70a1c4267520d67fd183dbea09cc0f7f02ee015108f8b3c0e794f6de71bc514`.
- Debian: manifest `a1644fa60236c5505815c0e3d46d4e86be278e38e1559b00a295b507f331cbba`, results `ad654d22afc98a03bdde08bc2fa5262093328b5df3eb1b7cdfdb75ef5b41515e`, actual contention checkpoint `2c71118ba522996ded09adb0ae52d63c25c227ebf855d1151b46f480450eaceb`, after-release checkpoint `da63568a638bf829296bddfeb5a012eb775de3c023238cccfc226793789a0b40`.

## B478 - Independent SDK business during occupied control (K07.03)

Frozen ab9780cb native Windows/Debian x64 first exact-source PASS. Ordinary driver SDK handler armed before authorized CLI update on another worker; actual candidate reaches startup gate, update process still pending, old and unrelated worker0 PIDs alive. Only then driver sends one real SDK Echo request to worker0. Independent SDK completed receipt, matching actual execution and audit observed within the held update interval before gate release; actual SDK call spans 15.9009/50.223865 ms inside 39.5862/61.038809 ms observed intervals. No latency SLA. Gate then released, update returns distinct worker PID, worker0 remains same PID, before/during/after ordinary calls have distinct IDs and execute once each; outer result matches inner SDK receipt. Ten exact Git sources, fixed artifacts, 36/28 CLI, four durable audits, copied DB integrity OK and zero live/outbox, original evidence hashes unchanged. Only K07.03 concurrent_channel/independent_call for ordinary isolated business during occupied control, not failed auth, raw transport, duplicate K07.02, pressure, full-family or current-mainline qualification.

- Tested commit: `28504ff346722a58dd6e451ca15a6ecd8416a87a`; tree `fee4e36d7506b17ac96ec99d88964463a11e153e`.
- Windows manifest/results: `c622cd9a805c3833639ea9c98e0f4fb792180999507da152daf697ec74d72048` / `6487d5292e0952fd35cd3a6ce82407a5cd8bb016cc9f88cb6741eff26d6f9a29`.
- Debian manifest/results: `8ec63a83c9579a28057dc131b74df1468269f2f4441ee5ffe0437e35c711941a` / `a71d030157f901081e522ba9838afbeefdaa9299064c92a68f31b28bfeded99d`.

## B479 - Retrospective exact post-drain live and root handle restoration (E10.02)

Reverified retained B438 frozen ab9780cb native Windows and Debian x64 evidence, tested revision ed19105f185fef78b6b0136c16d34e93de76b6cd/tree d86b1433d2b61b4b53bcb2b332036d9eccf306d8. All 13 ordinary attach/call/detach drains have zero live and outbox rows; actual 15 durable audits separately account for legitimate history. All three warmed root baseline samples agree (99 handles Windows, 25 FDs Debian), the ten active samples are 111/31, and each post-drain sample plus final sample returns exactly to 99/25. Original 8 source hashes and Git content, pinned products, 142/114 CLI records, exercise results, and forensic DB integrity independently checked; physical original DB/WAL/SHM and original manifest/result fingerprints unchanged. Added only E10.02 complete_drain/live and complete_drain/handles to the original witness, not a new run or a duplicated fingerprint. No proof of temporary frames, subscription cleanup, all process IDs, whole-process-tree resource recovery, saturation, long-term leak absence, full family, or latest mainline.

## B480 - Empty explicit file-config boot: health oracle not established

Frozen ab9780cb native Windows/Debian actual `--config` with zero domains, isolated fresh configured ledger and precreated root. Both runtime logs explicitly report active (0 domains). However, the attempted public CLI `call kernel.runtime` for QueryRuntime returned `incomplete invocation IPC frame` on both hosts throughout the bounded startup read. The pinned `call --help` says this entry is for business handlers, not kernel control operations; `--control-pipe` explicitly ignores `--config`. The attempted fixture therefore did not establish a supported health/registry oracle and is removed from the runnable inventory, with the original negative records retained. Do not credit A01.02 config_zero_domains, characterize as a product failure, infer routing or root behavior from boot log alone, or substitute another control-pipe boot. Frozen source follow-up: `src/main.rs::run_variant_smoke_test` explicitly returns `No domains declared in boot configuration` when the domain list is empty, so this alternative cannot establish the required health and registry oracle either. A01.02 remains an oracle SPEC_GAP for this entry; no additional runtime test or PASS credit.

- Attempted source `a851310d2fb47dca67f168bc12e2cf673749aab2`, tree `2a1314cbac14b7dec9466f048b26a36d77bbd2eb` (reverted).
- Windows manifest/results: `233439e16c96c0de03e11e308fec4785516fa9b9828e13bbaefb64e24aaa1cb0` / `125f63ad1a22880febf82dd1318574467484805b8637b477362dc085a2f8a8eb`.
- Debian manifest/results: `880d1c4323c4c155e7bad259236aace4ea9eb445a5f013822784bbe298438224` / `2d5cc45a944d41b7e7d66851ee8bb32c9fd379c595cd9db82b906fd3c2e84930`.

## B481: SDK-owned slot removal at normal close (E06.03)

Retrospective independent verification of retained B453, not another product run. Frozen ab9780cb native Windows and Debian x64, same test revision `94398239b26729500fe17b55e90dfe1fefa62c8e` and tree `01839031f0b2224db7bc8931fdb54a39f9c08d81`. The frozen SDK `stats()` explicitly reports only its own pending/result/orphan lengths, not Kernel state. Exact original raw counts on both hosts were (0,0,0) at baseline, (0,2,0) before shutdown and on_close, then (0,0,0) after `run_async` returned with `transport_closed=true`. The original independently observed two distinct peer effects and three matching durable audits, final zero live/outbox, route removal and source PID exit distinguish application execution and Kernel retention from SDK slots. Reverified eight exact test source blobs, frozen native artifacts, 26/20 actual CLI records, forensic copy integrity, original physical DB hashes and original manifest/results fingerprints. Augment only original B453 witness with `E06.03 sdk_close/local_slots` for Python; no new run or fingerprint, no inference about unexpected disconnect, pending/orphan-bearing workload, repeated cleanup, memory usage, transport queues, other SDKs, family or current mainline.

## B482: ordinary environment ASCII case alias rejection (A03.01)

Native Windows and Debian x64 first exact-source PASS on frozen ab9780cb. Public ordinary attach rejects two synthetic nonreserved environment keys differing only by ASCII case with invalid_spec and explicit cause. No candidate spawn marker or route exists; original peer PID remains the same and an ordinary call completes. The same candidate spec with only the valid uppercase synthetic key actually starts and registers; independent fixture reads exactly its synthetic value and distinct PID. Two separate actual receipts, effects and two durable audit entries agree; final live/outbox zero, forensic-copy SQLite integrity OK and original physical DB hashes unchanged, nine exact source hashes and pinned artifacts verified, 24/21 CLI records. Only A03.01 case_alias_collision/non_reserved_env, no reserved keys, real environment secrets, general validation, other entry, whole family or current mainline. Test `2acb623c447d74b37b1bcc65a000b8bae6264dcf`, tree `b2c1467137173ae7848e68b12a56a6eeafe10949`; original manifest/result fingerprints indexed in B482 witness.

## B483: documented Linux descendant ownership boundary (J13.03)

Documentary applicability review only, not a runtime run or PASS. The exact frozen candidate `ab9780cb1f42c665a1dec819b45ff2c82da157d9` edition `docs/versions/v0.0.9/capabilities/process-reaping.md` lines 28–34 (SHA-256 `f59fce831fa8fd6a9f586d30f15980e1334258048c33a1d7e1b0816cf1fd7498`) explicitly defines cleanup of the original generation process group and places descendants outside that group under the caller's independent lifecycle management. The frozen `src/supervisor/linux_guard.rs` (SHA-256 `8a0b86e6a62185f8de4f23310c7f44600cec827cd6aab5229be0a4a53247cf6b`) corroborates original group scope at line 261. This is the J13.03 documented ownership limit, not a demonstrated runtime failure or assurance for out-of-scope descendants. The previous B461 guard helper is part of Kernel implementation, not evidence of arbitrary descendant recovery outside its scope. No out-of-scope processes were created or tested; no variant PASS or fingerprint is added. J13.01 macOS remains a separate outside-current-native-x64 requirement, not passed by exemption.

## B484: logger flush entry applicability (H02.02 / H03.04)

The pinned Windows x64 and native Debian x64 candidate executables were independently SHA-256 verified, then their read-only offline built-in full discovery for `kernel.logger` returned exactly equivalent JSON (canonical SHA-256 `c975d8a6f959e9c732deed44cd3c75fbd6b7dd0b9a227b77be28bb19de8b57cc`). It exposes QueryLogs, QueryProgress, SubscribeLogs, UnsubscribeLogs, the log frame, and LogEvent; no registered Flush processor. The frozen source at `src/handler_discovery/builtin.rs:388` (blob content SHA-256 `e52796caf9c1dff7520e0084d52d82d2d5793347849f7aadf594b4d794c5d656`) confirms the directory. `src/services/logs/logging.rs:234` has a Rust `flush(timeout)` method (SHA-256 `a766754f77990c8d38dc8b4c751aa6897c26a7702ac894b495b8d2a0cf5d4eba`); it is not a registered domain handler. The versioned log-query pagination contract, line 44 (SHA-256 `3d726aee43451908283dc3a3762725324f8358a07697359c9fddbfcfd405b677`), explicitly states queries read already imported history and do not force flush. Thus the registered processor variants are unsupported in this frozen candidate; do not invent a Flush RPC or reinterpret polling as a flush. This is a public discovery applicability check, not evidence that internal Rust flush succeeds, fails or times out, and not a new runtime PASS or witness fingerprint.

## B485: frozen native headless normal-shutdown entry (J11.01 / J11.04)

Source applicability review, not a new execution or PASS. Frozen `ab9780cb1f42c665a1dec819b45ff2c82da157d9` `src/main.rs` lines 371–384 and 574–580 (SHA-256 `c4e4b67a05f1869681a6472a463dd3b407bba6e769f1ffe8f6ac8d9cacac08cb`) implements a returning headless shutdown path only for Windows; the non-Windows branches sleep indefinitely. `src/shutdown.rs` (SHA-256 `a4fcd6f25db2f0ee76a18ab8902accad555b29b10c4709fea5a659a5c0224416`) implements the Windows management event, as documented by the v0.0.9 variant guide. The separate interactive CLI does have a normal return path (`src/main.rs:555–559`, `src/frontend/interactive.rs:163–165`); the previous Linux smoke-mode process-exit witness B459 covered its own registration-only mode, not headless graceful shutdown. Do not substitute forced process termination, ordinary detach, or an interactive/smoke exit for an unexposed Linux headless normal shutdown entry, nor infer all Linux modes are unsupported. Linux normal shutdown PID/endpoint and documented Drop remain unproven in the intended lifecycle; no claimed variant is counted as PASS.

## B486: documented static-check proof boundary (A07.03)

Documentary applicability review only on frozen `ab9780cb1f42c665a1dec819b45ff2c82da157d9`, not an additional execution or PASS. The versioned Constitution, lines 77 and 181 (SHA-256 `05926f7ec790c97eb8cc2be7d7e03bb0cfbf8ee59db71633613122aa85ea5a43`), explicitly distinguishes the static gate from an OS sandbox and states that indirect calls require manual review. The corresponding Rust SDK contract, line 54 (SHA-256 `b7d8ece503de58352f8f4f68e1e1d9b7c29f11696519f8e303b7f874b87cf49c`), limits its proof to supported static analysis, not whole-program or operating-system isolation. The exact implementation file `src/diag/discipline.rs` (SHA-256 `dbf212e0c328441a8e650ec33942714dac787a78784d4b2f00f9c6ec50f1df4c`) exposes the corresponding static constitution check and per-language source scanning. This establishes the documented limit required by A07.03; it does not establish a general runtime isolation guarantee, coverage of all three SDK negative cases, or a new product defect. No circumvention probe was executed, no new workload or fingerprint is recorded, and no runtime acceptance is inferred.

## B487: actual release-artifact provenance (A01.05)

Read-only provenance review, not a new test or PASS. The public v0.0.9 release (https://github.com/CurioForges/Kernel/releases/tag/v0.0.9, published 2026-12-13T11:56:17Z) has an annotated tag `afc23766f8eb50af7070d88b03be9700a6e63bd0` which resolves to commit `0f357765d213713e6da66acf23fd370177b9fbad`. The remote tag refs and GitHub tag API agree. Local Git confirms this commit is an ancestor 15 commits behind the frozen Lab candidate `ab9780cb1f42c665a1dec819b45ff2c82da157d9`; the current remote tag list contains no tag pointing at that candidate. The published native Windows zip and Linux tar.gz exist (release metadata SHA-256 `d4e5ff36fd8eaf18bcb40c1d80fb370ceb90fdd479844fe3976ae77bb8ecb8a4` and `8c656754c30db042318af6561c27ab38b092002a175058403f6e0864e69bc7db` respectively), but they are distribution archives for the earlier tagged source, not the frozen candidate executables. Therefore A01.05's actual-release-artifact version/path requirement cannot be credited from the frozen locally built executable or an SDK package alone. Do not substitute the older public package, retag the candidate, or treat a version string as provenance. Mark this as an outstanding artifact applicability/provenance limitation; no assets were downloaded, no new PASS, no change to the candidate or its witnesses.

## B488: native original stopped process-group reclamation (J12.01)

Native Debian x64 only (J12.01 native Linux), frozen ab9780cb with retained pinned binaries. Existing exact-source process_group_crash now observed on the native Debian host, not the older CI artifact. Three owned original group members (domain leader plus two children) were independently checked by the fixture through process metadata and original pidfds. All three were stopped before owned Kernel SIGKILL (exit -9); all three original pidfds became readable before fixture cleanup. Initial ordinary SDK business receipt and post-restart independent worker receipt each match a distinct durable audit; new worker's physical effect recorded. Eight exact Git source hashes, ten CLI records, forensic-copy integrity OK, zero live/outbox, original physical DB hashes unchanged. Only the stopped original group variant (original_group_sigstop/forced_exit), not the separate non-stopped group, escaped descendants, Windows, real workloads, whole family or current mainline. Tested commit `d8dadf75ff0d45c9884e7c0218f79a4540f89f6a`, tree `80ac2113498d5f991dd8fcb9cce8da8691eea17b`. Manifest/result fingerprints are indexed in B488. Raw checkpoint SHA-256 before `a1c992d07dd54dab35e41b9602321d257176bd1f2c2613f3bfcd1f352ed59211`, exit `e809f3501973db0e9f9f198e0ae893558782ab664d5d38c8e726f2d0cc45ed35`, fault `0701d664a63d4d7f44c9a545449de0bad40c6bc7d6479aef909a6a49e7f3edea`.

## B489: native ordinary running original-group reclamation (J12.01)

Native Debian x64 only (J12.01 native Linux). First exact-source PASS on frozen ab9780cb for the separate ordinary non-stopped original-group variant; no SIGSTOP or injection into the group. Three lab-owned group members had exact parent/group/session metadata, original live pidfds and ordinary OS sleep state S/S/S before the isolated host SIGKILL (exit -9). All original pidfds became readable before fixture cleanup. Pre-exit real SDK receipt and distinct post-restart peer receipt match two durable audit rows, new peer execution recorded. Nine exact Git sources, eleven CLI records, pinned binary/wheel verified, forensic copy integrity ok, zero live/outbox, original physical hashes unchanged. Only original_group/forced_exit, no escaped/unmanaged descendants, Windows, physical power loss or whole family/current-mainline claim. Tested commit `367e2364aea1bf0cafb59fca565187a5eaba84f7`, tree `dd61ff800f98780c265e478ce09b2d7733477c5b`. Manifest and result fingerprints indexed in B489. Raw checkpoint SHA-256 before `d415cb926dd78e2767118d018e00fc98a206120b23409e9c5b397957d3011585`, exit `6cf5a2db6d0a762c72a4f4623935376ef4d2e21e04f0eaad68b2d853b5d997ef`, fault `33350287149b1cfc651295d09841132ecbbbbd4c2d30ef99d58347cf6421d998`.

## B490: documented versus implementation-only regex bounds (B04.04)

Read-only applicability review of frozen `ab9780cb1f42c665a1dec819b45ff2c82da157d9`, not a runtime run or PASS. The versioned public `docs/versions/v0.0.9/protocol/SDK_CONTRACT.md` lines 52–54 (Git blob `bc94bca219597becbe54fe8b23626be65dc4133b`) documents bounded regex compilation and backtracking, but does not specify numeric pattern-engine thresholds or a stable wall-time threshold. The exact source `src/handler_contracts.rs` lines 115–124 (Git blob `2019f0ef7a7688174e6603f70d0496744094d973`) supplies numeric compile-size, DFA-size and backtrack options to the dependency; those are implementation settings, not a version-documented acceptance boundary. They do not by themselves establish the resource cost or exact failure boundary of any individual expression. B367 independently verified the ordinary-pattern variant on both native platforms and remains the positive control. The `complexity_limit/version_documented` variant remains an explicit specification/acceptance gap: do not infer a public complexity threshold from internal settings, invent elapsed-time requirements, or construct pathological expressions to manufacture a passing witness. No new workload, PASS or fingerprint; no whole-family or current-mainline claim.

## B491: self-detach entry applicability (C11.02 / J07.03)

The actual pinned native Windows x64 and Debian x64 binaries were SHA-256 verified, and their read-only offline `handlers --builtin --view full --target kernel.supervisor --json` replies were byte-equivalent after canonical JSON serialization (SHA-256 `f13a462674b4de2ee23c712e01c4056a39a3e4b3e7f459dc56b1c7f2398e8d0c`). Exactly four domain_message operations are exposed: StartDomain, StopDomain, RestartDomain, UpdateDomain. No domain-message DetachDomain is registered. The frozen `ab9780cb1f42c665a1dec819b45ff2c82da157d9` Constitution line 39 (blob `810ec638faca45e8878b3b4498be605cd648d653`) matches those four; `operations/control-plane.md` line 67 (blob `2064c57aa5b99d54c0cff98b29ba301764442489`) documents detach as a separate control-plane action. Therefore the conditional self-domain detach variant has no native domain-processor entry on this candidate. The successful B120/B395 self-StopDomain and self-RestartDomain tests remain distinct existing evidence; a control-plane detach or an invented message type cannot satisfy the self-domain variant. No detach was invoked, no new execution witness or PASS, and no claim about reciprocal operations, OS resource disposal, the whole family or current mainline.

## B492: cross-listener cutover applicability (K04.03)

Read-only review of the exact frozen candidate `ab9780cb1f42c665a1dec819b45ff2c82da157d9`. Versioned `docs/versions/v0.0.9/capabilities/port-bindings.md` (Git blob `3c740e8595b1583d9ce73dcf09bcea930e65f273`) specifies stable public listeners, an application readiness gate, backend replacement on success and preservation/drain of established old connections. It does not specify a single simultaneous visibility point for all listeners. Frozen `src/supervisor/mod.rs:1438–1456` (blob `b66a39b1f234cfec9d1a1a429b8626339cea9080`) iterates prior-prepared candidate bindings, calls `relay.switch` individually, restores previous bindings on a switch or candidate-publication failure, and only then commits the candidate route. `src/services/ports.rs:100` (blob `655d7141a5cce9742b3d16f300d76819f0289fc9`) issues a per-relay switch request and updates its selected backend. These source facts do not establish that all listener changes become observable simultaneously. Earlier dual-native per-listener and failed-before-Ready evidence remains valid within its original scope; it cannot establish the cross-listener `all_listeners_simultaneous` variant. Record the latter as an outstanding guarantee/acceptance gap on this frozen revision; no induced partial switch, operational failure, new runtime PASS, fingerprint, current-mainline defect conclusion, or family qualification.

## B493: one public SDK fan-out with distinct target-resolved policies (C02.04)

New short exact-source native Windows x64 and Debian x64 PASS on frozen ab9780cb. Ordinary public Python SDK send to the documented kernel.runtime QueryRuntime and a separate isolated ordinary receiver declaring QueryRuntime with the same valid domain selector. No caller override or private SDK access. The real topology query returns the receiver's exact independently observed attach PID, active route and domain, with Ephemeral policy; the ordinary receiver emits one independent marker and its exposed receipt policy is Durable. One shared logical ID and seq, two different child IDs, eight sequential stages, matching terminal results, precisely two durable audit rows (outer driver and ordinary child) and none for the ephemeral query. Copied database integrity OK, empty live/outbox, original physical DB/WAL/SHM unchanged. Seven exact Git source hashes, pinned native artifacts, 16/14 CLI records, original result and manifest fingerprints indexed in B493. Tested commit 7441d4d0a9c7bf44f1114f867d0974d51c2c89ae, tree 992b616754601b728343a6d1787a1d80723d76ae. This proves only C02.04 mixed_if_supported; no replay or completed ephemeral identity reclamation, C05.04, arbitrary policy override, stress, entire family or current-mainline qualification.

## B494: completed ephemeral active record and retained gated sibling (C05.04)

Independent new short exact-source native Windows x64 and Debian x64 PASS on frozen ab9780cb, distinct from B493's ungated fan-out. Source ordinary SDK first waits for real ephemeral topology query terminal and the durable receiver's independent entry marker. Before allowing the durable sibling to complete, a second real topology query reports one ephemeral in flight (the second query itself), two durable records (outer and held child), three resident records and zero volatile records. The gate remains closed, outer call pending, the original durable child is actually Started with the same logical ID in SQLite and no business effect or terminal audit exists. On explicit release only that original child executes once; prior ephemeral result unchanged and exact durable child terminal correlates with its persistent audit. Twelve exact stages, two distinct durable audit records, no ephemeral query audit, forensic DB copy integrity OK, zero live/outbox and original physical DB hashes unchanged. Seven exact Git source hashes, both pinned artifacts, 16/15 CLI records; tested commit e017e3a2ec6cd9d8c7e729933661b6aed0e3727c, tree 0832c635f5bb251a728372f6d612b484ec14eb6b. Initial independent verifier incorrectly required the durable Started receipt to arrive before the second query Sent; Linux delivered Started after that unrelated Sent yet before second query terminal, true receiver-entry gate and SQLite Started remained proven. Corrected verifier without re-running product. Held proof SHA256 Windows 2b1db4f2e1931c4092276ecec4a95432eb7ce5933305921071c375de8716448b / Linux d305cc807a9312281ec6ae5efc0ce0e8639a1cccc1d8ace5bcf7fce86e2f6b59. Only the two C05.04 child variants (finished ephemeral active record and retained other), no claim of deletion of the mixed submission identity/dedup cache, replay, pressure, or qualification of entire family/current mainline.

## B495 - Cross-facility atomicity applicability boundary (M03.03)

Reviewed the frozen candidate `ab9780cb1f42c665a1dec819b45ff2c82da157d9`, not current mainline. The versioned `docs/versions/v0.0.9/architecture/ARCHITECTURE.md` (Git blob `baf5183e6448d22b13288dd855547f9518fcca89`) treats durable delivery, C4 and logs as separate infrastructure capabilities; `protocol/SDK_CONTRACT.md` (blob `bc94bca219597becbe54fe8b23626be65dc4133b`) describes independent persistent log acceptance and C4 staging/adoption. `src/lib.rs` (blob `71e55df1c0fa6a7e51788079fee493b3dc7b87f4`) assembles the separate ledger, log hub and object hub against the owned database. In the actual source, `src/services/ledger.rs` (blob `02be6e88b28b18e8bd08830a1e6dfb2482fd27e7`) commits the durable message and outbox within its own transaction; `src/services/logs/log_spool.rs` (blob `79348c6b81826a19e60dba167c7ff829a24cdf99`) accepts a log in `pending_logs` and imports separately; `src/services/objects.rs` (blob `ae3e04448ae09a978c71faf198f83a682e3131d6`) persists its index, renames the staged file and updates the metadata. Sharing database ownership is not a cross-facility transaction. No signed all-or-nothing contract across these three independent operations was found. The earlier post-commit recovery evidence (M03.02) remains valid for its individually observed operations only; it cannot establish a combined cutoff or all-or-nothing semantics. M03.03 is an applicability boundary, not a new runtime PASS; no combined crash, global transaction, new evidence fingerprint, or current-mainline claim is made.

## B496 - Exact live process-tree identity baseline restored after ordinary drain (E10.02)

Frozen ab9780cb native Windows and Debian x64 PASS, exact test commit `f2f3a034b79848f2c07419afea7ede7e582b7084`, tree `4db85b53d413a8a82aaf15a77f466a832dbf6bff`. Three independent baseline censuses agree on live process IDs, creation times and parents, including the persistent independent keeper. Three ordinary attach/call/detach rounds observe a single additional live worker, then its exit and exact baseline restoration: Windows 3 -> 4 -> 3, Debian 2 -> 3 -> 2 each time. Independent regular keeper calls bracket the exercise. All five actual durable execution records and terminal audit payloads agree; each drain has no live/outbox, final forensic copy integrity OK, original database/WAL/SHM hash unchanged. Eight exact source blobs and both pinned products, 34/33 real CLI records. The first Windows run passed but checkout CRLF conversion prevented byte-identical provenance; retained as infrastructure provenance limitation and excluded from the witness, rerun against the exact LF checkout. Linux independent verifier initially confused identical detach records using equality lookup; corrected to ordinal positions without rerun. Only E10.02 complete_drain/pids for observed live root and descendant tree in this bounded ordinary scenario; no claim of escaped descendants, hidden handles or subscriptions, load or long-term stability, whole-family qualification or current mainline.

## B497 - C4 retention across kernel history cleanup applicability (G07.02)

Read-only applicability review, frozen `ab9780cb1f42c665a1dec819b45ff2c82da157d9`. Both pinned native binary SHA-256 values were verified and their offline `handlers --builtin --view full --json` results are identical canonical JSON (SHA-256 `b7f592f2b2f05669406a5cc553cbdadf6717d153847e489742a6c96403c4b202`): eight built-in targets, no kernel ledger/audit or log-history cleanup operation. `StorageDelete` deletes domain business records; `StorageObjectDelete` explicitly deletes objects and their index, not a history-retention control. The versioned C4 contract (`protocol/SDK_CONTRACT.md`, blob `bc94bca219597becbe54fe8b23626be65dc4133b`, lines 163-191) specifies separate indexed objects and explicit deletion; `capabilities/log-query-pagination.md` (blob `c58a033067e48f3dddc6decdc5f6eca0029dc42f`, line 44) specifies history reads. The frozen built-in catalog source (`src/handler_discovery/builtin.rs`, blob `fd15a63adbdfd34f341e760e86f0b5e4a9d7aa79`) matches the actual catalog. Previous detach/restart retention observations retain their original scope. No documented kernel history cleanup entry was identified, so `history_cleanup` remains a specification/applicability gap; ordinary domain-record deletion, limited observation buffers, or manual database edits must not substitute for it. No cleanup was performed, no runtime PASS or new witness, and no inference about long-term expiry, whole-family qualification or current mainline.

## B498 - Conditional variant applicability: exact missing-key match and telemetry control/sample (F04.01, H13.01)

Frozen `ab9780cb1f42c665a1dec819b45ff2c82da157d9`, read-only contract/source review of the remaining Cartesian combinations. F04.01 `missing/exact`: the versioned `capabilities/storage-query-pagination.md` line 22 (blob `ff91d141dd2afb9087dea6d8e0bf0fcf4b0fa3d9`) defines exact matching of each filter value in data or params and distinguishes explicit null from absence. `src/services/storage.rs:668-677` (blob `5f691c2baf7a229fc7c6ed23806523e5500386e5`) compares each lookup to `Some(expected)`; absence is not a JSON filter value. A filter omitting the key does not test missing-key matching. The remaining missing/exact combination therefore has no corresponding documented filter predicate; B143's actual null/missing negative and other exact matches remain unchanged.

H13.01: the pinned native catalogs from B497 (canonical SHA-256 `b7f592f2b2f05669406a5cc553cbdadf6717d153847e489742a6c96403c4b202`) list SubscribeTelemetry and UnsubscribeTelemetry as dedicated controls and explicitly exclude them from caller-defined telemetry. In frozen `src/router.rs:1640-1710` (blob `e29cbf6bc348c8f89c73c6f22f1e911e6e1908da`), the two reserved branches insert/remove the subscriber and complete a control receipt; only the other branch emits telemetry. Thus `custom_telemetry/control` and `reserved_control/sample` are contradictory combinations under this valid target contract, not two extra expected positive executions. The already retained B270 native evidence credits only custom/sample and reserved/control. Do not invent alternate semantics, malformed frames or unsupported predicates to fill the matrix. Both findings document applicability only; no new execution, PASS, fingerprint, whole-family qualification or current-mainline claim.

## B499 - Retrospective temporary journal residue accounting (E10.04)

Reverified the original native Windows and Debian x64 B293 results, frozen `ab9780cb1f42c665a1dec819b45ff2c82da157d9`, tested revision `f91fa1cf133c4f7c2cfef62c221df26a67b25e8c` / tree `0d537ccfb5ef15157da3ba63148543b9d1177a20`, not another product run. The original accepted SQL journal checkpoint contains exactly one marked serialized record with 254 UTF-8 bytes on both hosts while its corresponding main history is empty; after the existing recovery the marker has zero pending records and zero serialized payload bytes, with the legitimate main history entry retained once (22 UTF-8 bytes of message text, not the journal's JSON value). Final forensic copies independently show the entire `pending_logs` table empty (0 rows, 0 payload bytes), verified import cursor at or beyond original sequence, exact marked history and original business audit, zero live/outbox, and integrity OK for both databases. Original physical DB/WAL/SHM hashes and manifest/results fingerprints unchanged; seven source digests match exact tested Git blobs and original retained Debian source, pinned products verified, 9/7 CLI records. Held/drained checkpoint SHA-256 Windows `1573a80f55c7db26917bb3a72219f9004a79f4f83c7a0fdcaf078855e86e83a1` / `6307996805df64223599dd078f9cc97410c23d3d830e031ed90fb12b3932fea2`, Debian `0ecbea02750a7c0102a37d2ccc1a2c3b75466aaf8f7e2f16ebf9df73fc06e7eb` / `fce143656eea4c53f0afddc3ccd43c03218a7ba56e84cc976c10d0f4af72f581`. Initial Linux verifier incorrectly interpreted `systemd-detect-virt`'s nonzero bare-metal exit as a failure; corrected read-only verification only. Augment original B293 witness with E10.04 temporary_residue/records and /bytes for the measured log journal, not physical allocation, other temporary resources, load, whole-family qualification or current mainline. No new workload, injection or duplicated fingerprint.

## B500 - Handler discovery filter combination applicability (B10.02)

Read-only review of frozen candidate `ab9780cb1f42c665a1dec819b45ff2c82da157d9`, not current mainline. The versioned `docs/versions/v0.0.9/protocol/SDK_CONTRACT.md` (blob `bc94bca219597becbe54fe8b23626be65dc4133b`, lines 76-86) specifies exact case-sensitive AND filtering and successful empty matches; diagnostics cover invalid view, scope and filter types. Frozen `src/handler_discovery.rs` (blob `c6abb9f1e3615e3d3a2b992b801c018e87fab540`, lines 49-83, 106-123, 322-324) validates each argument independently and conjunctively matches target and handler. There is no separate invalid-combination rule for individually valid filter values. Existing B191 native Windows/Debian evidence already showed valid mismatches, including target provider.incoming with handler outgoing, returned empty and that invalid types/unsupported view or scope returned explicit errors. Those remain their original witnesses. The B10.02 invalid_combination rejection is not a documented separate behavior of this candidate; do not reinterpret successful empty intersections as failures, nor manufacture a combination error to fill the matrix. Record the remaining variant as a specification/applicability gap only, without new runtime execution, PASS, evidence fingerprint, or whole-family/current-mainline conclusion.

## B501 - Historical ledger read boundary (C09.03 and D11.03)

Read-only contract/source reconciliation against frozen `ab9780cb1f42c665a1dec819b45ff2c82da157d9`. The versioned Constitution (blob `810ec638faca45e8878b3b4498be605cd648d653`, line 59) places historical identity/result reads in SQLite on demand. This is not a declaration of a new external query operation. The previously verified B497 native catalog has eight built-in targets and no distinct audit/ledger-record query. `QueryObserver` is explicitly a bounded recent-event read (catalog source `src/handler_discovery/builtin.rs:657-669`, blob `fd15a63adbdfd34f341e760e86f0b5e4a9d7aa79`), not a terminal persisted-record read; `QueryLogs` is log history, not ledger history. The frozen ledger implementation (blob `02be6e88b28b18e8bd08830a1e6dfb2482fd27e7`) has actual internal `get_persisted_record` at 876-878, `record_for_message` / `read_audit` at 1000-1023, and `read_disk` at 1025 onward; the on-demand read uses optional results and collapses SQLite/conversion errors to absence. The router (blob `e29cbf6bc348c8f89c73c6f22f1e911e6e1908da`, duplicate path around lines 1026-1034) uses the receipt read internally. Therefore C09.03 needs evidence from the actual existing internal ledger API for both committed terminal variants, not merely an independent SQLite read or an observation-event result; that remains an unproven test-access/evidence boundary, not a finding that internal API is absent. For D11.03, the B257 checker and zero-domain-boot witnesses remain valid, but the on-demand historical diagnostic path has no corresponding public ledger query in the frozen catalog and the internal read does not expose a distinct decoding diagnostic. Do not infer explicit diagnostic behavior from the checker or synthesize a public entry. This is static applicability/limitation documentation only, not new product execution, PASS, evidence fingerprint, new defect reproduction, modification of the frozen candidate, or current-mainline conclusion.

## B502 - Local deadline and cancellation controls after terminal receipt (L02.01)

New `sdk_terminal_local_controls`, frozen ab9780cb native Windows and Debian first exact-source PASS, test revision `6d8ab19e1f30019c60ce4c7b06b9584cb41e8759`, tree `81babda21e433867eda1a49261c34b951c306e0f`. Both ordinary SDK requests separately observe all four true receipt callbacks including Completed before invoking local wait controls. A zero-timeout wait on the cached terminal returns the same result (not a timeout exception); independently a new local task waiting for an already received terminal is cancelled before its first step, then a later wait returns that exact original result. Both local slots return to baseline and subsequent use of consumed ID returns unknown_message. Independent verifier binds two distinct target executions, two target audits plus outer audit, 15/14 actual CLI records, eight byte-exact test sources, both pinned artifacts, zero live/outbox and integrity OK in forensic copies with original database/WAL/SHM hashes unchanged. Proof SHA-256 Windows `865322caa2cb90fe0db645cc7067c7b1fea19b0f89cc3dada994de9a88a16db4` / Debian `5cd470621eae752dce4ba37a542d6d49828e703314fbc34af655f594eda885f5`. Initial independent verifier retained unrelated filename; corrected verifier only, no product rerun. Credits only the after-terminal configured deadline and local cancellation variants, not an actual timeout exception after terminal, already-running waiter cancellation, pre-submit, simultaneous race, other SDKs, entire family or current mainline.

## B503 - Caller deadline and cancellation before initial SDK send step (L02.01)

New `sdk_pre_submit_local_controls`, frozen ab9780cb native Windows and Debian first exact-source PASS, test revision `84d5a41687a689ceee565c33c0b2d20048ce766a`, tree `e067900cd00428f5e0908595493ffb2fa5b13872`. An actual caller-owned asyncio wait_for with zero deadline on the SDK send coroutine yields TimeoutError before its first step; independently cancellation of a newly created SDK send task before the first step yields CancelledError. Neither creates any observed target write, callback, pending/result/orphan slot, durable target identity or execution. The subsequent ordinary positive control uses the same SDK and target, one unchanged wire write with matching sequence, all four real receipt callbacks, one target execution and exact target audit plus the outer call audit. Independent verifier matched 14/13 CLI records, eight exact source blobs, pinned kernel/wheel, final copied database integrity OK and zero live/outbox, original physical DB/WAL/SHM hashes unchanged. Proof SHA-256 Windows `5d19b7b35e6030e375fdbf232b1c36088d180aa3e520ad1d4e83117df9c2698f` / Debian `e2ab83d4cf2ec8679111b906450608d84e6ccc86395599e58057901a5cefba68`. Only the caller-scheduling timeout and cancellation before submission; not an SDK-internal timeout or interrupted physical write/admission, other SDKs, simultaneous races, entire family or current mainline.

## B504 - Pre-admission invalid target phase applicability (C01.02)

Static applicability review of the original B272 unregistered-target control, not another execution. At the frozen candidate `ab9780cb1f42c665a1dec819b45ff2c82da157d9`, `src/router.rs:2424,2445-2478` (blob `e29cbf6bc348c8f89c73c6f22f1e911e6e1908da`) explicitly returns TargetInvalid for absent/inactive targets before delivery: validation failure records its initial terminal status, emits that receipt and returns, rather than advancing through the accepted delivery path. The frozen SDK contract (blob `bc94bca219597becbe54fe8b23626be65dc4133b`, line 127) separately identifies a handler-side target_invalid after a delivery; that is not this pre-admission control. The original B272 tested revision `70be79ba5d3acbbf91b4ea26a6b0adbc8bee540c` / tree `1e5777b2ae390347f250bfff7e588a413d6fefb5`, `scenarios/cases/delivery_policy_trajectories.py` (blob `151b67657465e7cead70b856f0666aee4c7a0738`, lines 94-99,119), explicitly requires exactly one terminal for missing.work, and checks actual entries and effects separately; the already-credited B272 native evidence retains only terminal_as_applicable for invalid_target_control. Consequently C01.02 invalid_target_control x sent/received/started are inapplicable to that unregistered-target control, not missing successful delivery phases and not a reason to synthesize or require intermediate receipts. Do not generalize this to a target which actually receives a message, or to another SDK or current mainline. This does not add a new PASS, witness fingerprint, execution, or whole-family qualification.

## B505 - Missing payload at SDK versus transport boundary (F01.05)

Frozen source applicability check, without modifying the candidate or executing a transport frame. In ab9780cb, src/core/protocol.rs (blob c6dd5b6c8d8ab199de108241aac3ab14045be686), OutboundMessage data at lines 406-408 has serde(default = "default_empty_object"), whose implementation at 502-504 returns an empty JSON object. An absent transport data field therefore has a defined decoded default, not an independently representable missing persisted JSON value. The frozen Python SDK (sdk/python/atelier_sdk/__init__.py blob b750f27102b4ffcc338d267e36d0581f14f54c0d, lines 187-216) independently normalizes an omitted argument to an empty object and always emits the data field. B140 tested revision 7b30dfa3300a3d145bab303f4fda50ac06403bd3 / tree ca40f2b22c9772ae39f8401e6344d2bf228e27fd, fixture blob 743c50ca8a16d81e24ff48496f9176385370796d and case blob 2de829a2d2796b1660ded67fa20d9fc2b15b8e79: omitted SDK argument round-trips as {}, explicit null as null and nonexistent record as an empty result. Thus retain the existing explicit-null and object witnesses; the SDK omission is real historical evidence of the SDK default but not direct evidence of the absent transport field. The unresolved missing-field variant needs a legitimate decoder-boundary oracle if interpreted as a transport omission, not a new storage data type, raw forged frame, or substituted missing record. No new execution, PASS, fingerprint, full-family or latest-mainline claim.

## B506 - Drain counter ownership and observability (E10.02)

Read-only applicability analysis at frozen ab9780cb1f42c665a1dec819b45ff2c82da157d9. The actual transport owner src/services/outbox.rs (blob 359c781e311a27f868b887ee747353f29fcbc27a, 570-581 and 601-612) deletes an acknowledged temporary frame, decrements its per-lane count, drops the temporary connection when both lanes are empty, and resets temporary_pending and other transport state at close. Separately src/router.rs (blob e29cbf6bc348c8f89c73c6f22f1e911e6e1908da, 2867-2873) removes the four generation-specific subscription entries. Neither is the persisted business outbox table. The frozen public runtime result contract in src/handler_discovery/builtin.rs (blob fd15a63adbdfd34f341e760e86f0b5e4a9d7aa79, 582-634) exposes topology, process, ledger counts, observation drops and logging error; the actual response at router.rs:1939-1940 confirms observation drops and logging error, not these two occupancy counts. Retained B438/B479 real persistent live/outbox and process-handle restoration, and B496 real process-tree drain, do not directly measure these private counts. E10.02 temporary_frames and subscriptions remain legitimate unproven internal-state oracles; absence of a public count is an evidence-access limitation, not proof of a product leak or absence of the cleanup implementation. Do not infer zero from handle restoration, zero durable outbox, or absence of a removed route alone, and do not invent a new public diagnostic or re-run a proven case. No new execution, PASS, evidence fingerprint, whole-family or current-mainline verdict.

## B507 - Rejected replacement when old registration is not active (B02.03)

Static boundary for frozen ab9780cb1f42c665a1dec819b45ff2c82da157d9. The registry branch in src/router.rs (blob e29cbf6bc348c8f89c73c6f22f1e911e6e1908da, 1217-1233 and 1249-1296) compiles the whole proposed registration before mutating active routes. An invalid batch returns contract_invalid before publication and, for the matching candidate generation, clears the candidate ready flag. A valid matching candidate instead sets its private candidate handlers/ready; stale generation registration is a separate rejection; a valid active generation may extend/replace its own handlers. The versioned SDK contract (blob bc94bca219597becbe54fe8b23626be65dc4133b, line 78) distinguishes inactive entries retained in discovery from private candidate/draining generations. Thus B02.03 active_old=no is not simply the Cartesian inverse of the B370 live-route overwrite: an absent prior route cannot be proved preserved as a prior instance, while an inactive retained contract or a private candidate requires its own generation-specific before/after oracle. The existing B268 (fb2867c772eb30673715ad3b05eac764b427eddd) and B368 (4ab79cadc179c940eb4f61bd08af24db09215f98) establish rejected novel routes stay absent in ordinary active-domain mixed batches, and B370 (df1f0107f689d3197ca261d2b82dc77de4a9cc79) is the actual active-old replacement witness; none alone establishes a replacement of a retained inactive contract. Keep the latter variant unproven, separate from novel-route atomicity, and avoid inventing an inactive callable old route or construing candidate publication as active registration. No new execution, PASS, fingerprint, or full-family/current-mainline claim.

## B508 - Subscription cancellation versus callback registration lifetime (L07.04)

Frozen candidate `ab9780cb`: versioned SDK_CONTRACT.md lines 107–108 and 215 (blob bc94bca219597becbe54fe8b23626be65dc4133b) expressly separates SDK-local callback registration from Kernel-side subscription and documents automatic Kernel teardown when the domain terminates/faults. Python SDK lines 396–417, 432–453 (blob b750f27102b4ffcc338d267e36d0581f14f54c0d), Node lines 297–303, 625–635 (blob 53dc6c7c1d92de199b806ec823987c1ed7331a1a), Rust lib.rs 209–218 (blob ec4b1b7fdbe5d9d3e843898ba1431092bd204640) and facilities.rs 35–42 (blob a167b73f5075d6b805069a30b7a9d0e5bad578e6) corroborate independent local registration: unsubscribe issues the Kernel control request; it does not remove registered callbacks. The existing B80/B81 and B421/B422 native evidence already demonstrates exclusion while unsubscribed and new delivery after resubscription without requiring registration again. Consequently the L07.04 cancel_subscription/callbacks variant cannot require local callback removal: that would change the documented re-subscription behavior. Physical local callback-object reclamation on close requires separate lifetime evidence and is not inferred; no tasks/handles or heap reclamation claim. This records the specific oracle applicability gap, not a product defect, new runtime qualification, new fingerprint, or PASS. Original event-delivery evidence stays unchanged.

## B509 - Explicit Rust SDK possible submission classification (L02.03)

Frozen ab9780cb native Windows and Debian x64 exact-source PASS with a verified released atelier-sdk 0.0.9 Rust crate. The actual public SDK send deadline expires after queue admission, returning local_timeout with submitted=true and message_id=None, zero callbacks, one retained orphan and no observed target execution or live/outbox admission at a controller-held isolated SQLite writer transaction (independent competing writer returns SQLITE_BUSY). Following lock release, without resending, the same single ordinary target invocation yields four matching callbacks, one actual execution and a matching authoritative Completed result retrieved by the subsequently known ID; local pending/orphan/result slots return to zero. Independent verification 10 exact Git blobs, six pinned Rust SDK files, crate/executable/Cargo.lock fingerprints, 13 CLI records and four durable audits per platform; forensic-copy integrity OK, live/outbox zero and original DB files unchanged. First Debian run passed behavior but git archive produced CRLF bytes not the exact Git blobs; retained separately and excluded; native Debian rerun uses exact blobs and verified. Credit L02.03 Rust possibly_submitted only, not physical wire send count at timeout, definitive admission at local decision, disconnect/EOF, other SDKs, whole family or current mainline. Tested commit 6dc3a1a01736e17b7dfbed77833c7edf2c697221, tree 8068c297ec7b2896803734234866d0aaddc9f07c.

### B510 — B459 original native Linux smoke-cleanup PID evidence (J11.04)

No product rerun or additional result fingerprint. The original B459 diagnostic records `cleanup_requested` and `child_exit_after_cleanup` for the exact registered worker PID/generation; its independent process observation found the old kernel and worker exited, and the later owner and worker used different PIDs. The original eight exact source bytes, frozen kernel and SDK hashes, eight CLI records, one fresh business receipt and durable audit, and unchanged original database files after forensic-copy integrity verification were rechecked. This adds the narrow Linux PID witness to B459 only, not normal headless shutdown, Drop, arbitrary descendants, endpoint/handle reclamation or current-mainline qualification. Original manifest/result SHA-256 remain unchanged. Smoke diagnostic SHA-256 `7964ba529cf49a0dbaa0b0f525f030c90e6a0cf5680a05247b097446d5e35351`.

## B511: Rust SDK receives an old Python receipt after successful rolling cutover (M02.01)

Native Windows and Debian x64 first exact-source PASS on frozen ab9780cb. Two independent public Rust SDK caller domains use the verified release crate. A held old Python request is Started; replacement readiness remains gated, ordinary old-contract new request completes; release readiness, independently query distinct new instance/contract, and complete a new-contract request before releasing original old request. The old request finally returns its own matching ID/result to Rust, with exactly three target entries/effects and old effect after new completion, no replay. Independently verify 11 exact source hashes and six frozen crate files, matching Cargo.lock, pinned executables and wheel, actual Rust binary, 32/31 CLI rows, 10/9 durable audit rows, copied DB integrity and zero live/outbox with original files unchanged. Only M02.01 rust/peer_declared/ready_hold_then_success/old_receipt; neither rejected candidate nor different source/receiver, entire family, worst-case concurrency or current mainline.

Test commit `689cd5c7370bb4731c040406ceb4d5c666b27394`, tree `b9238dd101eeae3808be0a1ea0c7184e8e73a012`. Frozen release crate SHA-256 `4d52e0f9a750c88e2163e8c1378b6782eca054200367ea72f81e6a9c9fd27c21`; matching consumer Cargo.lock `972f95da46a91b799db4343fb4aa8b2005fb16e52c2d12f45b32b77eb86a3c82`. Manifest/results fingerprints are indexed once under B511.

## B512: Rust SDK receives the old Python receipt after a rejected rolling candidate (M02.01)

Frozen ab9780cb native Windows and Debian x64 first exact-source PASS. Two real Rust SDK domains use the verified release crate against a Python worker. While an old durable request remains Started, a replacement enters its controlled on_start, then rejects startup and exits; update_failed and unchanged original instance/legacy contract are observed through independent discovery. A normal current-contract request is rejected and the failed candidate never handles business. An ordinary Rust invocation after rejection completes on the old worker, then the original held request returns its own matching ID and result. Exactly two target entries/effects in reversed completion order; no replay. Independent 13 exact Git source hashes, six frozen crate source files, identical Cargo.lock, pinned executables/wheel/crate, real Rust binary, 33/35 CLI records and ten exact audit rows each, forensic-copy integrity and zero live/outbox with original DB files unchanged. Only M02.01 rust/peer_declared/failed_control/old_receipt; not whole family, current mainline, or other candidate failure mechanisms.

Test commit `44f74c6811c9deb0ac972e8bb4405ecc4ab0aa7b`, tree `2d8ea3198a0aa6f3d9003a22d7b8ca67f9b804d6`. Frozen crate SHA-256 `4d52e0f9a750c88e2163e8c1378b6782eca054200367ea72f81e6a9c9fd27c21`, consumer Cargo.lock `972f95da46a91b799db4343fb4aa8b2005fb16e52c2d12f45b32b77eb86a3c82`. Manifest/result fingerprints indexed once under B512.

## B513 - Cross-platform unmanaged descendant ownership boundary (J12.04)

Static applicability review of frozen ab9780cb1f42c665a1dec819b45ff2c82da157d9, independently read from its exact Git object. The versioned Constitution line 157 (blob 810ec638faca45e8878b3b4498be605cd648d653) and control-plane contract line 78 (blob 2064c57aa5b99d54c0cff98b29ba301764442489) expressly limit Windows abnormal-exit reclamation to the managed Job boundary; the documented opt-out or attachment failure instead has best-effort explicit-stop cleanup, not an automatic crash guarantee, and does not modify the host Job. Source config.rs:173-175,205-207 (blob a486885f5024faac6bec97608890f881faa255ba), supervisor/mod.rs:545-552 (blob b66a39b1f234cfec9d1a1a429b8626339cea9080), and supervisor/job.rs:39-75,78-97,108-147 (blob 210d97ddba61e29ec329ec078d97aa47e16f91e5) corroborate default enabled configuration, per-generation assignment and best-effort fallback rather than a second permanent containment guarantee. The Linux contract in process-reaping.md:34 (blob 7e92ad536059af988d0151ca1c617bddd30d5359) restricts assurance to the original managed generation group and delegates unmanaged descendants to independent lifecycle ownership. This complements B483 (J13.03 Linux documentation boundary) and B169 (J13.02 observed normal default/opt-out containment and explicit detach); B169 does not establish behavior for unmanaged descendants or unexpected Kernel exit. For the J12.04 cross-platform requirement, the correct test oracle must distinguish the documented exemption from a failure of managed group/Job reclamation, with separately owned fixture cleanup. No out-of-scope processes or abnormal termination were initiated. No new runtime PASS, run fingerprint, whole-family qualification, or current-mainline finding; retain prior evidence exactly as scoped.

## B514 - C04 retained identity window and existing test-access boundary

Read the exact frozen ab9780cb1f42c665a1dec819b45ff2c82da157d9 Git objects. MESSAGE_IDENTITY.md (blob a42a9b6cb8b95222eb4548a5186cbf5c0b5162c9) distinguishes resident positive sequences, evicted deduplicated submissions, pure Ephemeral completion, and zero-sequence opt-out. The implementation nucleus.rs (blob 0e7942f37d0f87a761de7bb186ac5342faadf27f, 65, 113-130, 167-186, 200-222, 401-408) establishes the generation-scoped fixed window and high-water decision, including the separate Ephemeral lifecycle. The existing product tests already include stale_seq_beyond_the_window_is_rejected (nucleus.rs:524-537, in-memory core) and stale_submission_beyond_the_dedup_window_is_rejected_instead_of_reexecuted (tests/cases/unit/identity.rs:206-230, blob 475260ca65cf5dbc0edea843613dcecb775158ec, in-memory facade with missing target and explicit rejection). They are useful existing test code, not proof of independently observed business executions or evidence that these tests have run on both native frozen artifacts. Python public send assigns its sequence internally (blob b750f27102b4ffcc338d267e36d0581f14f54c0d:187-205), Node does likewise (blob 53dc6c7c1d92de199b806ec823987c1ed7331a1a:119-134), and Rust send/send_many does so inside its ordinary state transition (blob ec4b1b7fdbe5d9d3e843898ba1431092bd204640:262-288). Thus existing normal SDK sequence/identity evidence cannot be relabeled as all C04.01/C04.02/C04.03 boundary variants. Retain the independent requirements, distinguish internal test-code existence from product execution, and do not synthesize a replay through private transport or change the frozen artifact. No new tests run, no PASS or fingerprint, no current-mainline or full-family verdict. The frozen fixed bound is not a recommendation for the current redesign.

## B515 - Documented Linux REPL normal Drop (J11.01)

Frozen ab9780cb first exact-source native Debian x64 PASS. The versioned VARIANT_GUIDE.md line 87 documents the `--cli` demonstration frontend; its actual menu option 0 returns normally and exercises the kernel ownership Drop path, distinct from B459 smoke exit and the Windows host event. The test copied ten exact frozen Git demo/SDK files to a new isolated directory, started the two original demo child domains, and used menu 1 to verify both active routes and actual child process identities. Ordinary menu 2/3 completed one request per child, each with all four real receipt stages and exactly matching durable audit. Menu 0 returned code 0; both child PIDs were absent and the actual diagnostic recorded cleanup requested and child exit after cleanup with matching generations. The supervisor terminated owned child processes during normal kernel exit; this does not imply a cooperative child exit. Independent six exact Git test sources, ten frozen source blobs, pinned kernel and wheel, original log inspection and two precise audit rows from a forensic copy (integrity OK, live/outbox zero; original DB/WAL/SHM hashes unchanged). Native run 0.89 s. Only J11.01 documented_drop/linux_x64 via ordinary REPL exit; not ordinary headless shutdown support on Linux, shutdown with pending work, endpoint reclamation, unmanaged descendants, Windows or full-family/current-mainline claim.

Tested commit `abe94b33fa8889f983e3051e249afa653a86d187`, tree `16534ed2a08138fce0113c7e2f96291b585420c9`. Original REPL log SHA-256 `62fdd3a69fc123f6e81f059131079cdd3b263e97254c20ea7e5c046210790009`; manifest/result fingerprints are indexed once under B515. Run this case with `LAB_FROZEN_KERNEL_SOURCE` pointing to a local Git checkout containing the exact frozen Kernel revision, the pinned Linux binary and wheel, and native Python 3 and Node.js on PATH. No source checkout is modified; only Git blob bytes are copied into the isolated test root.

## B516 - SDK release age versus actual registration incompatibility (L08.03 / L08.04)

Read-only comparison of exact historical and frozen Git objects. The v0.0.9 release notes (blob `4325f2ba438ac0b7fada3d0fe7bb30fb01780f20`, line 10) recommend a matching runtime/SDK and document the v0.0.8 breaking change: name-only registration is no longer supported. The frozen SDK_CONTRACT.md (blob `bc94bca219597becbe54fe8b23626be65dc4133b`, lines 21-24, 43-46, 57-66) defines registration rejection in terms of declared business contracts, not a negotiated SDK package-version equality check. The protocol's ordinary domain frames and OutboundMessage (src/core/protocol.rs:363-409, blob `c6dd5b6c8d8ab199de108241aac3ab14045be686`) do not carry such a package-version field. Frozen `handler_contracts.rs:127-172` (blob `2019f0ef7a7688174e6603f70d0496744094d973`) rejects a name-only string with `handler_contract_required`, and the positive integer `version` belongs to the producer's handler contract, not the SDK release. `router.rs:1217-1233,1249-1296` (blob `e29cbf6bc348c8f89c73c6f22f1e911e6e1908da`) rejects compilation before route publication and does not mark the matching rejected candidate ready.

An actual historical incompatible shape is identifiable: v0.0.7 tag resolves locally to `df903c96391521f4496d94cbe5ce8f3c69191bb2`, whose Python registration at 665-674 (blob `237de2552f48e7efb5881161e6319e68077052f1`) and Node at 638-655 (blob `b66747dac195fef7e28a0cb9fdde42d1814f695c`) send a list of names and descriptions without awaiting a registration receipt; Rust at 504-508 (blob `f4c7b169023343337b6f6a8eb9158afe69ff52c6`) sends the old name list but awaits its registration result. The v0.0.8 tag `e9f637c428c775d9040f828765cd93f63a89af82` already uses declared contracts in all three startup paths. Actual startup diagnostics therefore cannot be inferred to match across historical SDKs merely from the frozen kernel rejection. For these qualification variants, use a verified genuinely incompatible historical package and a normal public handler registration; independently observe actual registration failure, candidate/route state and old-generation positive control. Do not assert a generic package-version mismatch or count a same-version invalid contract as an older-package run. Historical sources were read, not built or installed; no new native execution, PASS, run fingerprint, current-mainline finding or whole-family verdict.

## B517: Rust normal SDK shutdown with an actual known-ID waiter (L05.03)

Frozen ab9780cb native Windows and Debian x64 first exact-source PASS. A real Rust public send obtains a known ID, and its untimed wait_result is polled and independently observed Pending. A separate Python target is already Started and waiting at a normal business gate. The Rust caller invokes public shutdown; before its application runtime exits, the existing waiter reports transport_closed (reason sdk closed, submitted=true, error message_id absent; the fixture retains the actual known ID), and SDK result slots decline from one to zero. The ordinary on_close keeps the application runtime alive to observe the existing waiter, not to fabricate or cancel it. Source process/route disappear in 57.6/46.7 ms. Peer state remains identical (Started, one outbox, no audit/effect). Only after separately releasing the target, one original effect and exact completed audit plus an independent control complete. The local waiter status is not the peer business terminal. Eleven exact Git test sources, six frozen crate files, matching Cargo.lock, pinned kernel/wheel/crate and actual Rust executable, 12/13 CLI observations and three exact audits; independent forensic-copy integrity OK/live and outbox zero with original physical files unchanged. This credits only Rust known_id/normal; B408 Node and B474 Python negative evidence remains; no unbound request, faulted shutdown, whole-family, or current-mainline claim.

Test commit `e7b4385f9ca0347796e5f9aa95f06727d70d02dc`, tree `4d4ce767efa4f8305f7df844ec0e1dbf2398926a`. Frozen crate SHA-256 `4d52e0f9a750c88e2163e8c1378b6782eca054200367ea72f81e6a9c9fd27c21`, matched consumer Cargo.lock `437ecf47e83928627f591165df2d45ba9ce0db933db96a859aa1a86e40bbfb03`. Both original manifest/results fingerprints are indexed once under B517.

## B518: Windows documented interactive frontend exit (J11.01)

Frozen ab9780cb native Windows x64 first exact-source PASS in 3.143s. Official --cli with ten exact original frozen demo/SDK Git source blobs. Menu 1 observed both Active and published real order.create and inventory.deduct handlers; independent OS process listing confirmed the actual Python and Node direct children under this isolated owner. Menu 2 and 3 each completed one real four-stage invocation; the two message IDs, targets and output data match exact SQLite durable audit records. Menu 0 returned exit code 0 without detach or manual termination in the successful path; both managed child PIDs and owner were absent in independent OS checks. Both exact PID/generation diagnostics show cleanup_requested then child_exit_after_cleanup. This proves the normal owned kernel Drop path, not cooperative child shutdown (the children were terminated by the supervisor). Seven exact Git test sources, ten frozen demo/SDK source blobs, pinned kernel and wheel; independent forensic-copy SQLite integrity OK, no live or outbox rows, original DB/WAL/SHM hashes unchanged. J11.01 documented_drop/windows_x64 only. B515 Linux remains separate, no rerun; no claim about pending activity, managed port endpoints, normal host event, unmanaged descendants, whole-family or current mainline.

Test commit `eb725ce26f3a23d9a908772d74fd95ff5c8e9329`, tree `4f8cba3e0d322287922da47344142358167eee31`. Original REPL log SHA-256 `9ee9486c3b1958f7bda20b80d90b4aa7e3b7dfdf9fbe74a72f22dd8ca4aa8e53`; manifest/result fingerprints indexed once under B518.

## B519: laboratory infrastructure maintenance (not new Kernel verdicts)

The original construction branch was aligned with the merged public standard (main `451928bd597a2b6df8a5da75e166761f87fd16d7`) without changing its frozen Kernel candidate or prior evidence. Both document conflicts had the same substantive engineering acceptance standard; the branch retains its actual Windows/Linux invocation instructions and current implementation index. GitHub's actual site build at run 52271911634 exposed missing psutil during scenario discovery; the lab now declares its process-inspection dependency and installs it in the existing site build. Independent full Windows tool-unit execution then exposed SQLite handle retention in the test fixture and read-only ledger query and CRLF conversion of immutable evidence source snapshots on Windows. Close those owned SQLite connections explicitly (unchanged SQL and verdict checks), and mark the published source snapshots byte-preserving. All 41 original snapshot Git blobs had the correct SHA-256; their checkout bytes were restored exactly, no snapshot content or original run fingerprint changed. Full Windows laboratory unit suite: 83 passed; static site build: 368 cases, 136 families, 9 published reports; inventory, plan, evidence and diff checks passed. Historical runs remain identified by their exact original tested sources; the resource-closure change is not a retroactive source identity or a new Kernel runtime result. No Kernel process, pressure, or long-running test was executed; no new variant witness.

## B520: applicability of a discovery filter combination (B10.02)

Frozen candidate `ab9780cb1f42c665a1dec819b45ff2c82da157d9`, static source/contract review only, not an added runtime witness. The public SDK_CONTRACT.md handler-discovery table at lines 70–85 (blob `bc94bca219597becbe54fe8b23626be65dc4133b`) defines domain, target and handler as exact case-sensitive filters combined by AND; empty strings are unset. An empty match returns count zero. It describes invalid view, scope and filter type errors, and the response-budget refusal, not a separate error for contradictory valid filter values. Frozen handler_discovery.rs (blob `c6abb9f1e3615e3d3a2b992b801c018e87fab540`) Query::parse at lines 49–83 validates individual options, and matches_filter at 111–113 plus project at 229–313 perform conjunction/projection without a combination validator. Router query_handler_catalog calls the same parser; offline built-in query also parses the same options. The older handler_discovery_views fixture (B191) already actually returned an empty result for valid mutually nonmatching domain/target and handler/target filters on both native hosts, and tested invalid individual values/types; its limitations explicitly excluded invalid combination. Do not reinterpret a documented empty match as an explicit rejection, invent a filter combination that the public contract never rejects, or duplicate those existing runs. The independent B10.02 invalid_combination requirement remains an applicability/specification gap, pending an actual contract-defined prohibited combination or maintainer clarification; no PASS, no new run fingerprint, no change to the oracle or candidate.
