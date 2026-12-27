"use strict";

// Only for the web page: the CV is pasted, or read from a file into the box.

const box = useCvBox();
startPanel(box.get, { onReset: () => box.set({ text: "", warnings: null }) });
