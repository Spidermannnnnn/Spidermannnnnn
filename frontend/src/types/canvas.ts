export type NodeCategory = 'material' | 'avatar' | 'subtitle' | 'transition'

export interface DramaNodeData {
  label: string
  category: NodeCategory
  duration: number
  config: Record<string, any>
}

export interface DramaNode {
  id: string
  type: 'drama-node'
  position: { x: number; y: number }
  data: DramaNodeData
}

export interface DramaEdge {
  id: string
  source: string
  target: string
}

