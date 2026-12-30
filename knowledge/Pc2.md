# 重构成功率（Pc2 / Pc2）
来源：A(5)；D 表1
自愈性，受扰段、恢复段、退出重构段，单位 1，越大越好。
输入 records.events，字段 attacks, defended, recovered, rebuilt。
计算式为 rebuilt / (attacks - defended - recovered)。
成功重构总数 ΣCon 除以需重构总数 Σ(EN−ERN−Rec)。同一批事件中剔除防御成功和直接恢复成功，避免重复计数。
