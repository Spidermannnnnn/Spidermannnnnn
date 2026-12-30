﻿﻿﻿﻿﻿﻿<template>
  <div class="dashboard">
    <el-row :gutter="16">
      <el-col :span="6">
        <el-card shadow="hover">
          <div class="stat-item">
            <div class="label">总任务数</div>
            <div class="num">{{overview.total_task}}</div>
          </div>
        </el-card>
      </el-col>
      <el-col :span="6">
        <el-card shadow="hover">
          <div class="stat-item">
            <div class="label">成功任务</div>
            <div class="num">{{overview.success_task}}</div>
          </div>
        </el-card>
      </el-col>
      <el-col :span="6">
        <el-card shadow="hover">
          <div class="stat-item">
            <div class="label">失败任务</div>
            <div class="num">{{overview.failed_task}}</div>
          </div>
        </el-card>
      </el-col>
      <el-col :span="6">
        <el-card shadow="hover">
          <div class="stat-item">
            <div class="label">累计渲染时长(分钟)</div>
            <div class="num">{{overview.total_consume_minutes?.toFixed(2)}}</div>
          </div>
        </el-card>
      </el-col>
    </el-row>
    <el-row :gutter="16" style="margin-top:16px">
      <el-col :span="6">
        <el-card shadow="hover">
          <div class="stat-item">
            <div class="label">账户余额</div>
            <div class="num">¥{{(overview.balance ?? 0).toFixed(2)}}</div>
          </div>
        </el-card>
      </el-col>
      <el-col :span="6">
        <el-card shadow="hover">
          <div class="stat-item">
            <div class="label">当前套餐</div>
            <div class="num small">{{overview.plan_name || '未订阅'}}</div>
          </div>
        </el-card>
      </el-col>
      <el-col :span="6">
        <el-card shadow="hover">
          <div class="stat-item">
            <div class="label">剩余渲染额度(分钟)</div>
            <div class="num">{{overview.remaining_render_minutes ?? 0}}</div>
          </div>
        </el-card>
      </el-col>
      <el-col :span="6">
        <el-card shadow="hover">
          <div class="stat-item">
            <div class="label">累计充值时长(分钟)</div>
            <div class="num">{{(overview.total_recharge_minutes ?? 0).toFixed(2)}}</div>
          </div>
        </el-card>
      </el-col>
    </el-row>
    <el-row :gutter="16" style="margin-top:16px">
      <el-col :span="12">
        <el-card title="每日渲染任务量">
          <div ref="chartRef1" style="height:320px"></div>
        </el-card>
      </el-col>
      <el-col :span="12">
        <el-card title="每日时长消耗/充值">
          <div ref="chartRef2" style="height:320px"></div>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>
<script setup lang="ts">
import {ref, onMounted, onUnmounted, nextTick} from 'vue'
import * as echarts from 'echarts'
import {getOverview, getRenderDaily, getBillingDaily} from '@/api/dashboard'

const overview = ref<any>({})
const chartRef1 = ref<HTMLDivElement>()
const chartRef2 = ref<HTMLDivElement>()
let chart1:echarts.ECharts|null = null
let chart2:echarts.ECharts|null = null
let ro1:ResizeObserver|null = null
let ro2:ResizeObserver|null = null

function ensureChart(el: HTMLDivElement|undefined, chart: echarts.ECharts|null, ro: ResizeObserver|null) {
  if (!el) return {chart, ro}
  if (chart) return {chart, ro}
  if (el.clientWidth === 0 || el.clientHeight === 0) return {chart: null, ro: null}
  const c = echarts.init(el)
  const observer = new ResizeObserver(() => c.resize())
  observer.observe(el)
  return {chart: c, ro: observer}
}

async function load(){
  const oRes:any = await getOverview()
  overview.value = oRes

  const renderData:any = await getRenderDaily()
  const renderRows = Array.isArray(renderData) ? renderData : (renderData.data || [])
  const xData = renderRows.map((i:any)=>i.date)
  const yData = renderRows.map((i:any)=>i.count)
  nextTick(()=>{
    const el = chartRef1.value
    const build = () => {
      const r = ensureChart(el, chart1, ro1)
      chart1 = r.chart; ro1 = r.ro
      if (!chart1) { setTimeout(build, 160); return }
      chart1.setOption({
        tooltip:{},
        xAxis:{type:'category',data:xData},
        yAxis:{type:'value'},
        series:[{type:'bar',data:yData, name:'任务数'}]
      })
    }
    build()
  })

  const billData:any = await getBillingDaily()
  const billRows = Array.isArray(billData) ? billData : (billData.data || [])
  const group:Record<string,{render:number,recharge:number}> = {}
  billRows.forEach((item:any)=>{
    if(!group[item.date]) group[item.date] = {render:0,recharge:0}
    if(item.type==='render') group[item.date].render = item.minutes
    else group[item.date].recharge = item.minutes
  })
  const keys = Object.keys(group).sort()
  nextTick(()=>{
    const el = chartRef2.value
    const build = () => {
      const r = ensureChart(el, chart2, ro2)
      chart2 = r.chart; ro2 = r.ro
      if (!chart2) { setTimeout(build, 160); return }
      chart2.setOption({
        tooltip:{},
        xAxis:{type:'category',data:keys},
        yAxis:{type:'value'},
        series:[
          {type:'line',name:'渲染消耗',data:keys.map(k=>group[k].render)},
          {type:'line',name:'充值时长',data:keys.map(k=>group[k].recharge)}
        ]
      })
    }
    build()
  })
}
onMounted(()=>load())
onUnmounted(()=>{
  ro1?.disconnect(); ro2?.disconnect()
  chart1?.dispose(); chart2?.dispose()
  chart1 = chart2 = null
})
</script>
<style scoped>
.stat-item .num {font-size:28px;font-weight:bold;color:#409eff}
.stat-item .num.small {font-size:20px}
.stat-item .label {color:#666}
</style>
