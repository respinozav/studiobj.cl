import { api, OptimizeImageResult } from '../services/api';

const MAX_ORIGINAL_BYTES = 10 * 1024 * 1024; // 10 MB
const NGINX_SAFE_BINARY_BYTES = 680 * 1024; // 680 KB (~906 KB en Base64, seguro bajo 1 MB de Nginx)
const PRE_SCALE_MAX_DIM = 1600;

export interface ProcessedProductImage {
  dataUrl: string;
  originalBytes: number;
  compressedBytes: number;
  reduced: boolean;
  infoText: string;
}

export function formatBytesKB(bytes: number): string {
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

async function hasJpegMagicBytes(file: File): Promise<boolean> {
  const buffer = await file.slice(0, 3).arrayBuffer();
  const bytes = new Uint8Array(buffer);
  return bytes.length >= 3 && bytes[0] === 0xff && bytes[1] === 0xd8 && bytes[2] === 0xff;
}

function readFileAsDataUrl(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ''));
    reader.onerror = () => reject(new Error('No se pudo leer el archivo de imagen.'));
    reader.readAsDataURL(blob);
  });
}

function loadImageElement(src: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error('No se pudo decodificar la imagen JPEG.'));
    img.src = src;
  });
}

function canvasToJpegBlob(canvas: HTMLCanvasElement, quality: number): Promise<Blob> {
  return new Promise((resolve, reject) => {
    canvas.toBlob(
      (blob) => {
        if (!blob) {
          reject(new Error('No se pudo pre-escalar la imagen en el navegador.'));
          return;
        }
        resolve(blob);
      },
      'image/jpeg',
      quality
    );
  });
}

async function preScaleForNginxIfNeeded(file: File): Promise<string> {
  const originalDataUrl = await readFileAsDataUrl(file);
  if (file.size <= NGINX_SAFE_BINARY_BYTES) {
    return originalDataUrl;
  }

  const img = await loadImageElement(originalDataUrl);
  let width = img.naturalWidth || img.width;
  let height = img.naturalHeight || img.height;

  if (width > PRE_SCALE_MAX_DIM || height > PRE_SCALE_MAX_DIM) {
    const scale = Math.min(PRE_SCALE_MAX_DIM / width, PRE_SCALE_MAX_DIM / height);
    width = Math.max(1, Math.round(width * scale));
    height = Math.max(1, Math.round(height * scale));
  }

  const canvas = document.createElement('canvas');
  const ctx = canvas.getContext('2d');
  if (!ctx) {
    throw new Error('No se pudo inicializar el lienzo de pre-escalado.');
  }

  const qualitySteps = [0.88, 0.8, 0.72, 0.62, 0.5];
  let currentWidth = width;
  let currentHeight = height;

  for (let round = 0; round < 3; round++) {
    canvas.width = currentWidth;
    canvas.height = currentHeight;
    ctx.clearRect(0, 0, currentWidth, currentHeight);
    ctx.drawImage(img, 0, 0, currentWidth, currentHeight);

    for (const quality of qualitySteps) {
      const blob = await canvasToJpegBlob(canvas, quality);
      if (blob.size <= NGINX_SAFE_BINARY_BYTES) {
        return readFileAsDataUrl(blob);
      }
    }

    currentWidth = Math.max(320, Math.round(currentWidth * 0.8));
    currentHeight = Math.max(320, Math.round(currentHeight * 0.8));
  }

  const fallbackBlob = await canvasToJpegBlob(canvas, 0.5);
  return readFileAsDataUrl(fallbackBlob);
}

/**
 * Valida JPG/JPEG real (extensión, MIME, tamaño <= 10 MB y magic bytes 0xFF 0xD8 0xFF),
 * pre-escala en canvas si supera 680 KB para evitar HTTP 413 en Nginx y optimiza en backend a <= 400 KB.
 */
export async function validatePreScaleAndOptimizeJpeg(file: File): Promise<ProcessedProductImage> {
  const lowerName = file.name.toLowerCase();
  if (!lowerName.endsWith('.jpg') && !lowerName.endsWith('.jpeg')) {
    throw new Error('Solo se permiten imágenes con extensión .jpg o .jpeg.');
  }

  if (file.type !== 'image/jpeg') {
    throw new Error('El tipo MIME del archivo debe ser image/jpeg.');
  }

  if (file.size > MAX_ORIGINAL_BYTES) {
    throw new Error('La imagen supera el tamaño máximo permitido de 10 MB.');
  }

  const validSignature = await hasJpegMagicBytes(file);
  if (!validSignature) {
    throw new Error('El archivo no es un JPEG válido (firma binaria incorrecta).');
  }

  const originalBytes = file.size;
  const preparedDataUrl = await preScaleForNginxIfNeeded(file);
  const result: OptimizeImageResult = await api.optimizarImagenProducto(preparedDataUrl);

  const origLabel = formatBytesKB(originalBytes);
  const finalLabel = formatBytesKB(result.compressed_bytes);
  const infoText = `Imagen JPEG optimizada: ${origLabel} → ${finalLabel} (límite máx. 400 KB).`;

  return {
    dataUrl: result.imagen_url,
    originalBytes,
    compressedBytes: result.compressed_bytes,
    reduced: result.compressed_bytes < originalBytes,
    infoText,
  };
}
