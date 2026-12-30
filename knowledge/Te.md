# 传输时延（Te / Te）
来源：A(5)；D 表1
隐蔽性，隐蔽模式段，单位 s，越小越好。
输入 records.hidden，字段 start_s, end_s, payload_bits。
计算式为 end_s - start_s。
隐蔽报文完成时刻减开始时刻。取完整单次事务，和正常模式同业务作对照，用链路与队列表核对排队、传播、处理和重传时间。
