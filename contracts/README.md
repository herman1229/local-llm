# 11 项指标数据字典 · v1

点击指标查看定义卡。字段相对 records 下对应记录，所有记录另含 refs 源编号。1 表示无量纲，↑ 越大越好，↓ 越小越好。详见[输入口径和手算](../docs/evaluation.md)及[待确认表](../docs/assumptions.md)。

|代码|指标|组|方向|单位|窗口|输入记录|计算式|
|---|---|---|---|---|---|---|---|
|Te|[传输时延](../knowledge/Te.md)|隐蔽性|↓|s|隐蔽模式段|hidden|end_s - start_s|
|Ce|[网络隐蔽性](../knowledge/Ce.md)|隐蔽性|↑|1|隐蔽模式段|methods|0.2 × min(5, Σ scores)|
|re|[隐蔽传输速率](../knowledge/re.md)|隐蔽性|↑|bit/s|隐蔽模式段|hidden|payload_bits / Te|
|Pe|[被检测率](../knowledge/Pe.md)|隐蔽性|↓|1|隐蔽模式段|monitor|detected / transmissions|
|PD|[有效通信概率](../knowledge/PD.md)|抗扰性|↑|1|受扰段|events|defended / attacks|
|eta_d|[网络性能衰减率](../knowledge/eta_d.md)|抗扰性|↓|bit/s²|受扰段|decline|(before_bps - end_bps) / (end_s - start_s)|
|TD|[网络在干扰下的传输时延](../knowledge/TD.md)|抗扰性|↓|s|受扰段|disturbed|end_s - start_s|
|rho|[有效性恢复率](../knowledge/rho.md)|自愈性|↑|1|恢复段|stable|restored_bps / initial_bps|
|Pc1|[恢复成功率](../knowledge/Pc1.md)|自愈性|↑|1|恢复段|recovery|switched / communications|
|Tcon|[重构时间](../knowledge/Tcon.md)|自愈性|↓|s|退出重构段|route|max(active_s) - start_s|
|Pc2|[重构成功率](../knowledge/Pc2.md)|自愈性|↑|1|受扰段、恢复段、退出重构段|events|rebuilt / (attacks - defended - recovered)|
