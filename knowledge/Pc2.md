# 重构成功率（Pc2）
来源：A(5)；D 表1
自愈性，受扰段、恢复段、退出重构段，单位 1，越大越好。
输入 records.events，字段 attacks, defended, recovered, rebuilt。
计算式为 rebuilt / (attacks - defended - recovered)。
分子为成功重构事件总数 ΣCon，分母为需重构事件总数 Σ(EN−ERN−Rec)。从同批受扰事件数中扣除防御成功和直接恢复成功的事件数，避免重复计数。
