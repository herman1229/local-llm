# 被检测率（Pe / Pe）
来源：A(5)；D 表1
隐蔽性，隐蔽模式段，单位 1，越小越好。
输入 records.monitor，字段 detected, transmissions。
计算式为 detected / transmissions。
按同一检验的被检测通信次数 Ne 除以总通信次数 Nall。网络级一次事务任一段命中只计一次，链路统计另列。Gnet、经验 CVaR 用于约束检验，不能代替实测被检测率。
