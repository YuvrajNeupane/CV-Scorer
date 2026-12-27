"use strict";

// Only for Word: the CV is the open document, and a line of it can be replaced.

const TYPING_PAUSE = 2000; // score again this long after the last change

/** Return the document as { text, warnings }. The server reads it like a .docx file. */
async function readDocument() {
  let xml;
  try {
    xml = await Word.run(async (context) => {
      const document = context.document.body.getOoxml();
      await context.sync();
      return document.value;
    });
  } catch {
    throw new Error("Word could not read this document. Select Score my CV to try again.");
  }
  return send("/extract", xml);
}

/** Make text from Word equal to the same text from the server. */
function plain(text) {
  return text
    .normalize("NFC")
    .replace(/[\u0000-\u0008\u000e-\u001f\u00ad\u200b-\u200f\u2060\ufeff]/g, "")
    .replace(/\s+/g, " ")
    .trim();
}

// A bullet that was typed as text, instead of one that Word draws.
const TYPED_BULLET = /^\s*(?:[•●▪■◦‣⁃∙·○◆❖➢►➤✓✔\ue000-\uf8ff]|o(?=\s))\s*/;

/** Split text after each space, so that the pieces join up to the same text. */
function pieces(text) {
  return text.match(/[^ ]* |[^ ]+$/g) || [];
}

/** Replace one line, if it is still the same and appears only once. */
async function replaceLine(oldText, newText) {
  return Word.run(async (context) => {
    const paragraphs = context.document.body.paragraphs;
    paragraphs.load("items/text");
    await context.sync();
    const same = paragraphs.items.filter(
      ({ text }) => plain(text.replace(TYPED_BULLET, "")) === plain(oldText),
    );
    if (same.length === 0) {
      throw new Error("This line has changed or could not be found, so nothing was replaced.");
    }
    if (same.length > 1) {
      throw new Error("This line appears more than once, so nothing was replaced. Copy it instead.");
    }

    const [paragraph] = same;
    const typed = paragraph.text.match(TYPED_BULLET)?.[0] ?? "";
    const wanted = typed + newText;
    const words = paragraph.getTextRanges([" "], false);
    words.load("items/text");
    await context.sync();

    // Change only the words in the middle that differ, because the new ones
    // take the formatting of the first word that they replace.
    const before = words.items.map(({ text }) => text);
    const after = pieces(wanted);
    if (before.join("") === paragraph.text) {
      let start = 0;
      while (start < before.length - 1 && before[start] === after[start]) start++;
      let end = 0;
      while (
        end < Math.min(before.length, after.length) - start &&
        before.at(-1 - end) === after.at(-1 - end)
      ) end++;
      const middle = after.slice(start, after.length - end).join("");
      const last = before.length - end - 1;
      if (last < start) words.items[start].insertText(middle, "Start");
      else words.items[start].expandTo(words.items[last]).insertText(middle, "Replace");
    } else {
      paragraph.getRange("Content").insertText(wanted, "Replace");
    }
    paragraph.load("text");
    await context.sync();
    if (plain(paragraph.text) !== plain(wanted)) {
      throw new Error("Word changed this line in an unexpected way. Press Ctrl+Z to undo it.");
    }
    return "Replaced. To undo it, click in the document and press Ctrl+Z.";
  });
}

async function start({ host }) {
  if (host !== Office.HostType.Word) return say("Open this panel from Word.", true);
  const scoreCv = startPanel(readDocument, { replace: replaceLine, onReset: () => scoreCv() });
  let timer;
  const changed = async () => {
    clearTimeout(timer);
    timer = setTimeout(scoreCv, TYPING_PAUSE);
  };
  await Word.run(async (context) => {
    context.document.onParagraphAdded.add(changed);
    context.document.onParagraphChanged.add(changed);
    context.document.onParagraphDeleted.add(changed);
    await context.sync();
  });
  await scoreCv();
}

if (window.Office) Office.onReady(start);
else say("Word could not load Microsoft's add-in file. Check your internet connection.", true);
