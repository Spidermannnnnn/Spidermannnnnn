<template>
  <div class="gift-wrap">
    <el-button type="danger" @click="sendLike">❤️ 点赞</el-button>
    <el-dropdown trigger="click">
      <el-button type="warning">🎁 送礼物</el-button>
      <template #dropdown>
        <el-dropdown-menu>
          <el-dropdown-item v-for="item in giftList" :key="item.name" @click="sendGift(item)">
            {{item.icon}} {{item.name}}
          </el-dropdown-item>
        </el-dropdown-menu>
      </template>
    </el-dropdown>
    <div class="notify-area">
      <div v-for="item in notifyList" :key="item.id" class="notify-item">
        <template v-if="item.type === 'like'">
          {{item.username}} 点了赞 ❤️
        </template>
        <template v-if="item.type === 'gift'">
          {{item.username}} 送出 {{item.gift_name}} x{{item.count}}
        </template>
      </div>
    </div>
  </div>
</template>
<script setup lang="ts">
import {ref, onMounted, onUnmounted} from 'vue'
const props = defineProps<{
  streamId: string
}>()

const giftList = [
  {name:"鲜花", icon:"🌸", price:10},
  {name:"火箭", icon:"🚀", price:999},
  {name:"爱心", icon:"❤️", price:1}
]
const notifyList = ref<any[]>([])
let ws: WebSocket | null = null

function connectWs(){
  const token = localStorage.getItem("token") || ""
  const proto = location.protocol === 'https:' ? 'wss:' : 'ws:'
  const url = `${proto}//${location.host}/ws/gift/${props.streamId}?token=${token}`
  ws = new WebSocket(url)
  ws.onmessage = (ev)=>{
    const d = JSON.parse(ev.data)
    const id = Date.now().toString() + Math.random()
    notifyList.value.push({...d, id})
    // 5s自动消失
    setTimeout(()=>{
      const idx = notifyList.value.findIndex(x=>x.id === id)
      if(idx>-1) notifyList.value.splice(idx,1)
    },5000)
  }
  ws.onclose = ()=> setTimeout(connectWs,2500)
}
function sendLike(){
  if(!ws || ws.readyState !== WebSocket.OPEN) return
  ws.send(JSON.stringify({type:"like"}))
}
function sendGift(item: any){
  if(!ws || ws.readyState !== WebSocket.OPEN) return
  ws.send(JSON.stringify({
    type:"gift",
    gift_name: item.name,
    gift_icon: item.icon,
    count: 1,
    price: item.price
  }))
}
onMounted(()=>connectWs())
onUnmounted(()=>ws?.close())
</script>
<style scoped>
.gift-wrap {
  display:flex;
  gap:10px;
  align-items:center;
  position:relative;
}
.notify-area {
  position:absolute;
  bottom:60px;
  left:0;
  width:320px;
}
.notify-item {
  background:rgba(0,0,0,0.65);
  color:#fff;
  padding:6px 10px;
  border-radius:6px;
  margin:4px 0;
  animation: fadeIn 0.3s;
}
@keyframes fadeIn {
  from {opacity:0;transform:translateY(10px)}
  to {opacity:1;transform:translateY(0)}
}
</style>
