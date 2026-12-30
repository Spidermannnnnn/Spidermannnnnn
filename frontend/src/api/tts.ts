import request from '@/utils/request'
export function ttsGenerate(data:{text:string, voice:string}){
  return request.post('/tts/generate', data)
}
export function getTtsVoiceList(){
  return request.get('/tts/voices')
}

