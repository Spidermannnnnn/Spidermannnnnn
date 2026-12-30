<template>
  <el-card>
    <template #header>直播间礼物面板</template>
    <el-row :gutter="12">
      <el-col :span="6" v-for="item in giftList" :key="item.id">
        <el-card shadow="hover" @click="sendGift(item)">
          <div style="text-align:center">
            <div>{{item.icon}}</div>
            <div>{{item.name}}</div>
            <div>{{item.price}}积分</div>
          </div>
        </el-card>
      </el-col>
    </el-row>
  </el-card>
</template>
<script setup lang="ts">
import {ref} from "vue";
import request from "@/utils/request";
const giftList = ref([
  {id:1,icon:"🎁",name:"礼盒",price:10},
  {id:2,icon:"🌹",name:"玫瑰",price:20},
  {id:3,icon:"🚗",name:"跑车",price:100},
  {id:4,icon:"💎",name:"钻石",price:500}
])

async function sendGift(item:any){
  await request.post("/api/v1/gift/send", {gift_id:item.id})
  alert(`送出${item.name}`)
}
</script>

