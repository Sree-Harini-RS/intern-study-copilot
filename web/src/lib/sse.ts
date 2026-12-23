export interface SseFrame {
  event: string
  data: string
}

// Splits a text stream into SSE frames (blank-line separated). Keeps a buffer between chunks.
export function createSseParser(onFrame: (frame: SseFrame) => void) {
  let buffer = ''

  function emit(block: string) {
    let event = 'message'
    const data: string[] = []
    for (const line of block.split('\n')) {
      if (line.startsWith(':')) continue
      const i = line.indexOf(':')
      const field = i === -1 ? line : line.slice(0, i)
      let value = i === -1 ? '' : line.slice(i + 1)
      if (value.startsWith(' ')) value = value.slice(1)
      if (field === 'event') event = value
      else if (field === 'data') data.push(value)
    }
    if (data.length > 0) onFrame({ event, data: data.join('\n') })
  }

  return {
    push(chunk: string) {
      buffer = (buffer + chunk).replace(/\r\n?/g, '\n')
      let end: number
      while ((end = buffer.indexOf('\n\n')) !== -1) {
        emit(buffer.slice(0, end))
        buffer = buffer.slice(end + 2)
      }
    },
    flush() {
      if (buffer.trim()) emit(buffer)
      buffer = ''
    },
  }
}
