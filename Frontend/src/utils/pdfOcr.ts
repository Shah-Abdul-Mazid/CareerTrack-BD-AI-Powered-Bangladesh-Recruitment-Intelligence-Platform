/**
 * Client-side OCR fallback for image-only / scanned PDFs (e.g. Microsoft Print to PDF).
 * Renders PDF pages via pdfjs-dist and runs Tesseract.js in the browser.
 */
export async function extractPdfTextWithOcr(file: File): Promise<string> {
  try {
    const pdfjsLib = await import('pdfjs-dist');
    const workerModule = await import('pdfjs-dist/build/pdf.worker.min.mjs?url');
    pdfjsLib.GlobalWorkerOptions.workerSrc = workerModule.default;

    const arrayBuffer = await file.arrayBuffer();
    const pdf = await pdfjsLib.getDocument({ data: arrayBuffer }).promise;
    const maxPages = Math.min(pdf.numPages, 2);

    const { createWorker } = await import('tesseract.js');
    const worker = await createWorker('eng');

    const pageTexts: string[] = [];
    try {
      for (let pageNum = 1; pageNum <= maxPages; pageNum++) {
        const page = await pdf.getPage(pageNum);
        const viewport = page.getViewport({ scale: 2.0 });
        const canvas = document.createElement('canvas');
        canvas.width = Math.floor(viewport.width);
        canvas.height = Math.floor(viewport.height);
        const ctx = canvas.getContext('2d');
        if (!ctx) continue;

        await page.render({ canvasContext: ctx, viewport, canvas } as any).promise;
        const { data } = await worker.recognize(canvas);
        if (data?.text) {
          pageTexts.push(data.text);
        }
      }
    } finally {
      await worker.terminate();
    }

    return pageTexts.join('\n').trim();
  } catch (err) {
    console.warn('Client-side PDF OCR fallback notice:', err);
    return '';
  }
}
