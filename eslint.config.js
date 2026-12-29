// Checks of the page scripts under custom_components. They run in the browser
// as they are: there is no build step, so nothing else would notice a typo.
import js from "@eslint/js";
import globals from "globals";

const noHtml = (property) => ({
  property,
  message: "Text from the gateway must never become HTML. Use textContent or append.",
});

export default [
  // Third-party files, byte for byte as published.
  { ignores: ["**/opus-pdf.js", "**/opus-pdf-worker.js", ".venv/**"] },
  js.configs.recommended,
  {
    files: ["custom_components/**/*.js"],
    languageOptions: {
      globals: { ...globals.browser, WorkerGlobalScope: "readonly" },
      sourceType: "module",
    },
    linterOptions: { reportUnusedDisableDirectives: "error" },
    rules: {
      eqeqeq: "error",
      // A leading underscore marks what is left unused on purpose.
      "no-unused-vars": [
        "error",
        { argsIgnorePattern: "^_", caughtErrorsIgnorePattern: "^_", ignoreRestSiblings: true, varsIgnorePattern: "^_" },
      ],
      "no-eval": "error",
      "no-implied-eval": "error",
      "no-new-func": "error",
      "no-var": "error",
      "prefer-const": "error",
      "no-restricted-properties": [
        "error",
        ...["innerHTML", "outerHTML", "insertAdjacentHTML"].map(noHtml),
      ],
    },
  },
];
