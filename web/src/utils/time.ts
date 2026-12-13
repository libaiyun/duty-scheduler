/** 班次时间展示用：HH:mm:ss → HH:mm（去掉秒） */
export function hm(t: string | null | undefined): string {
  return t ? t.slice(0, 5) : ''
}
