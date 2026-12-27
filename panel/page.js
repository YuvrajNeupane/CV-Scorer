"use strict";

// Only for the web page: the CV is pasted, or read from a file into the box.

let warnings = null;

// The layout of a file says nothing about text that was typed or pasted.
$("cv").addEventListener("input", () => (warnings = null));

onFile($("cv-file"), (file) => {
  $("cv").value = file.text;
  warnings = file.warnings;
});

startPanel(async () => ({ text: $("cv").value, warnings }));
