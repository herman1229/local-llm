# 案例二复算说明 · 接口 1.0

本例用合成的 T1 汇总量验证算法，保留来源编号方便对表。尚未接入现场设备或模拟完整采集流程。先运行下面第一条命令即可用标准库 Decimal 独立核对随附结果。后续命令用主程序重新计算，再让独立脚本检查新的输出。两条计算路径都不需要显卡、模型或原始 Word。

```powershell
python -X utf8 examples/recheck.py
python -m pip install jsonschema==4.23.0
python -X utf8 -m resilience.evaluate examples/case2.input.json -o results/replay.json
python -X utf8 examples/recheck.py results/replay.json
python -X utf8 -m unittest discover -s tests -p test_evaluation.py -v
```

[指标表](../contracts/README.md) · [机器字典](../contracts/metrics.json) · [输入 Schema](../contracts/input.schema.json) · [输出 Schema](../contracts/output.schema.json) · [样例输入](../examples/case2.input.json) · [预期输出](../examples/case2.output.json) · [待确认](assumptions.md)

## 对接与追溯

使用 UTF-8 JSON，Schema 为 Draft 2020-12。一个对象表示一次观测快照，runs 为同一数据上的若干次独立赋权。当前接口仅接受 synthetic、trial-v1、simulation_only。权重四组均须显式给出，不存在自动补齐。成功输出保留输入，新增算法版本、字典/策略/输入的规范序列 SHA-256、11 项明细、组分、全局权重、贡献和 R。失败时命令退出码 2，标准错误输出含 status=review 和 reason 的 JSON，不生成新分数。请检查退出码，旧输出不会自动删除。

A(5) 要求同一时钟和性能轨迹。case_id、flow、clock、trajectory 标识测试，windows 为隐蔽、受扰、恢复、退出重构的起止秒对。每个 records 项附非空 refs 编号列表，输出 metrics 的 record 指回输入量，windows 指回统计区间。源编号为演示占位，无对应设备文件。重复窗口应另存快照，避免覆盖。采集侧保留业务事务、链路与队列、监测、干扰、恢复重构和性能采样六类原表。

|记录|输入含义与单位|复核|
|---|---|---|
|hidden / disturbed|start_s、end_s 为该事务起止秒，hidden.payload_bits 为正确净荷 bit|窗内完整事务，时延大于零，同一事务计算 Te 和 re|
|methods / monitor|scores 以手段编号映射分值；detected 和 transmissions 为命中和总通信次数|分值在 [0,1]，按同一检验统计，命中不超过总数|
|events|attacks、defended、recovered、rebuilt 依次为受扰、防御成功、直接恢复成功、重构成功事件数|取同批事件跨窗最终结局，允许存在未解决事件|
|decline|start_s、end_s 为受扰起止秒，before_bps、end_bps 为前瞬间和结束时性能|Y(t)=Σαm Ym(t)，Ym 为统计窗内正确比特数除以窗长秒，αm 正且和为 1，与打分权重分开|
|stable / recovery|initial_bps、restored_bps 为初始与恢复稳定性能；switched、communications 为恢复成功和全网通信事件数|性能单位 bit/s，初始值大于零，成功次数不超过通信数|
|route|start_s 为启动秒，nodes 是完整路径节点清单，active_s 按节点给出生效秒|集合一致，在重构窗内且不早于启动|

计数为非负整数，所有分母须为正。程序仅做结构与数值一致性检查，不能凭汇总值验证时钟同步、去重、稳定判据或现场事件真假，故标 structural_only。输入使用常规双精度 JSON 数值，按解析后的十进制字符串转有理数，中间不舍入，输出转浮点。哈希按解析后的 JSON 排序键名、紧凑分隔、UTF-8 编码计算，不按文件排版计算。

## 纸笔复算

依据 A(4) 的方向与两级线性加权。试算令 z = min(1, max(0, 原值 / 上界))，收益型取 z，成本型取 1 − z。上下界及例外见 H01–H03。

|组|指标|原值代入|上界|得分|
|---|---|---|---:|---:|
|E|Te|10.4 − 10 = 0.4 s|2|0.8|
|E|Ce|0.2 × min(5, 1 + 1 + 1 + 0.75 + 0.25) = 0.8|1|0.8|
|E|re|8000 / 0.4 = 20000 bit/s|25000|0.8|
|E|Pe|4 / 20 = 0.2|1|0.8|
|D|PD|16 / 20 = 0.8|1|0.8|
|D|ηd|(1000000 − 600000) / (30 − 20) = 40000 bit/s²|100000|0.6|
|D|TD|21.6 − 21 = 0.6 s|2|0.7|
|C|ρ|900000 / 1000000 = 0.9|1|0.9|
|C|Pc1|2 / 20 = 0.1|1|0.1|
|C|Tcon|max(41.6, 43, 42.5) − 41 = 2 s|10|0.8|
|C|Pc2|1 / (20 − 16 − 2) = 0.5|1|0.5|

每组按上表行序，三轮 E 权重均为四个 0.25。各组内和组间分别加权求和。只有第一轮权重来自 C 案例二（4）。

|轮次|D 权重|C 权重|E / D / C 权重|RE / RD / RC|R|
|---|---|---|---|---|---:|
|基准|.4 .3 .3|.3 .25 .25 .2|.3 .4 .3|.8 / .71 / .595|.7025|
|模拟侧重抗扰|.5 .1 .4|.3 .25 .25 .2|.2 .6 .2|.8 / .74 / .595|.7230|
|模拟反馈|.5 .1 .4|.2 .2 .45 .15|.2 .3 .5|.8 / .74 / .635|.6995|

基准 RD = .4×.8 + .3×.6 + .3×.7 = .71，RC = .3×.9 + .25×.1 + .25×.8 + .2×.5 = .595，R = .3×.8 + .4×.71 + .3×.595 = .7025。也可直接加总 11 项的「组间权重 × 组内权重 × 归一化值」，例如 PD 贡献为 .4×.4×.8 = .128。第三轮自愈分提高，但自愈仍是最低分组，其权重从 .2 升到 .5，综合分下降。三轮测量相同，不能解读为设备性能变化。

更新字典后运行 `python -m resilience.spec` 重建 Schema、指标表和知识卡。公式描述不参与执行，修改公式须同步审核 evaluate.py、独立手算和回归结果。来源代号见 [知识清单](../knowledge/README.md)。
