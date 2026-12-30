# 有效通信概率（PD / PD）
来源：A(5)；D 表1
抗扰性，受扰段，单位 1，越大越好。
输入 records.events，字段 attacks, defended, recovered, rebuilt。
计算式为 defended / attacks。
防御成功事件总数 ΣERN 除以受扰事件总数 ΣEN。按业务能否保持要求判定，不用成功包占比，也不平均各时段概率。
