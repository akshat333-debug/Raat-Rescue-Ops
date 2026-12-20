// A spotter's photo: read its own time and place tags, then re-draw it to remove embedded EXIF. The report sends time and GPS separately.
export async function photoTags(file) {
  try {
    const { default: exifr } = await import('exifr') // loaded only when a photo is picked
    const t = await exifr.parse(file, { pick: ['DateTimeOriginal', 'latitude', 'longitude'], gps: true })
    return { taken_at: t?.DateTimeOriginal?.toISOString?.(), lat: t?.latitude, lon: t?.longitude }
  } catch {
    return {}
  }
}

const MAX_SIDE = 1600

export async function stripped(file) {
  const bmp = await createImageBitmap(file, { imageOrientation: 'from-image' })
  const k = Math.min(1, MAX_SIDE / Math.max(bmp.width, bmp.height))
  const c = document.createElement('canvas')
  c.width = Math.round(bmp.width * k)
  c.height = Math.round(bmp.height * k)
  c.getContext('2d').drawImage(bmp, 0, 0, c.width, c.height)
  return new Promise((ok) => c.toBlob(ok, 'image/jpeg', 0.85))
}
