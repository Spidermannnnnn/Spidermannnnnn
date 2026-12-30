﻿﻿﻿import request from '@/utils/request'
// 对齐后端 /api/v1/recharge（充值订单） 和 /api/v1/subscription/billing/log（账单流水）
export function createOrder(data) { return request.post('/recharge', data) }
export function getOrderList() { return request.get('/subscription/billing/log') }
