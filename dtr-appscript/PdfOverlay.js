/**
 * PdfOverlay.js — the only file that touches the PDF.
 *
 * Uses the PDFApp library (a thin wrapper over pdf-lib):
 *   https://github.com/tanaikech/PDFApp
 *   library key: 1Xmtr5XXEakVql7N6FqwdCNdpdijsJOxgqH173JSB0UOwdb0GJYJbnJLk
 *
 * pdf-lib appends new drawing operators to the existing page content, so the
 * original vector form (rules, headers, pre-typed times) is never rewritten.
 * Text uses a STANDARD-14 font, which means nothing has to be embedded.
 */

/**
 * @param {Blob} pdfBlob   source PDF
 * @param {Object} plan    result of buildPlan()
 * @param {string} family        standard font, e.g. 'Helvetica'
 * @param {string} italicFamily  oblique face, e.g. 'HelveticaOblique'
 * @return {Promise<Blob>} new PDF blob
 */
function stampPlanOnPdf(pdfBlob, plan, family, italicFamily) {
  var needsRect = plan.placements.some(function (p) { return p.patch; }) ||
                  (plan.rects && plan.rects.length > 0);
  if (needsRect) {
    // PDFApp.embedObjects only draws text and images, so a white patch needs
    // pdf-lib itself (pasted UMD) — see the doc note.
    if (typeof PDFLib !== 'undefined' && PDFLib.PDFDocument) {
      return stampWithPdfLib_(pdfBlob, plan, family, italicFamily);
    }
    console.warn('White patch requested but pdf-lib is not loaded; ' +
                 'the patch will be skipped. Paste the pdf-lib UMD build or use ' +
                 "the label option {patch: 'none'}.");
  }
  var object = placementsToEmbedObject(plan.placements,
                                      family || 'Helvetica',
                                      italicFamily || 'HelveticaOblique');
  if (!plan.placements.length) {
    return Promise.resolve(pdfBlob);
  }
  return PDFApp.setPDFBlob(pdfBlob)
    .embedObjects(object)
    .then(function (newBlob) {
      if (!newBlob || newBlob.getBytes().length < 100) {
        throw new Error('PDFApp returned an empty blob');
      }
      return newBlob;
    });
}

/**
 * Full pdf-lib pass: needed whenever placements carry a `patch` rectangle.
 * Draws the white patch first, then the text on top.
 */
function stampWithPdfLib_(pdfBlob, plan, family, italicFamily) {
  var uprightKey = family || 'Helvetica';
  var obliqueKey = italicFamily || 'HelveticaOblique';
  return PDFLib.PDFDocument.load(new Uint8Array(pdfBlob.getBytes()))
    .then(function (doc) {
      var sf = PDFLib.StandardFonts;
      return Promise.all([
        doc.embedStandardFont(sf[uprightKey] || sf.Helvetica),
        doc.embedStandardFont(sf[obliqueKey] || sf.HelveticaOblique),
        doc.embedStandardFont(sf.HelveticaBold)
      ]).then(function (fonts) {
        var pages = doc.getPages();
        (plan.rects || []).forEach(function (r) {
          var page = pages[r.page - 1];
          if (!page) throw new Error('page ' + r.page + ' not found');
          page.drawRectangle({
            x: r.x, y: r.y, width: r.width, height: r.height,
            color: PDFLib.rgb(0, 0, 0)
          });
        });
        plan.placements.forEach(function (p) {
          var page = pages[p.page - 1];
          if (!page) throw new Error('page ' + p.page + ' not found');
          if (p.patch) {
            page.drawRectangle({
              x: p.patch.x, y: p.patch.y,
              width: p.patch.width, height: p.patch.height,
              color: PDFLib.rgb(1, 1, 1)
            });
          }
          var font = p.font === 'HelveticaBold' ? fonts[2]
                   : p.italic ? fonts[1] : fonts[0];
          page.drawText(p.text, {
            x: p.x, y: p.y, size: p.size,
            font: font,
            color: PDFLib.rgb(0, 0, 0)
          });
        });
        return doc.save();
      });
    })
    .then(function (bytes) {
      return Utilities.newBlob(Array.prototype.slice.call(bytes),
                               'application/pdf',
                               pdfBlob.getName() || 'stamped.pdf');
    });
}

/* ---------------------------------------------------------------- *
 * OPTIONAL: no-library variant (paste pdf-lib UMD as a script file)
 * ---------------------------------------------------------------- *
 * Replace stampPlanOnPdf() with the following when you cannot add a
 * library. The pdf-lib UMD build must be pasted into a project file:
 *
 *   PDFLib.PDFDocument.load(bytes) -> page.drawText(text, {x,y,size,font})
 *   -> PDFDocument.save() -> Utilities.newBlob(bytes,'application/pdf')
 *
 * function stampPlanOnPdfNoLibrary(pdfBlob, plan, family) {
 *   return PDFLib.PDFDocument
 *     .load(new Uint8Array(pdfBlob.getBytes()))
 *     .then(function (doc) {
 *       return doc.embedStandardFont(family || 'Helvetica').then(function (font) {
 *         var pages = doc.getPages();
 *         plan.placements.forEach(function (p) {
 *           pages[p.page - 1].drawText(p.text, {
 *             x: p.x, y: p.y, size: p.size, font: font
 *           });
 *         });
 *         return doc.save();
 *       });
 *     })
 *     .then(function (bytes) {
 *       return Utilities.newBlob(Array.prototype.slice.call(bytes),
 *                                'application/pdf', 'stamped.pdf');
 *     });
 * }
 */
