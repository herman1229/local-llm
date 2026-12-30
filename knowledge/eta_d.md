# 网络性能衰减率（ηd / eta_d）
来源：A 表1、(5)；D 表1
抗扰性，受扰段，单位 bit/s²，越小越好。
输入 records.decline，字段 start_s, end_s, before_bps, end_bps。
计算式为 (before_bps - end_bps) / (end_s - start_s)。
Ymax 取攻击开始前瞬间 Y(tb−)，Ymin 取结束时 Y(te)，两者之差除以持续秒数。不能在窗口内寻找极值。
