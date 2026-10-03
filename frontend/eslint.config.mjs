import nextCoreWebVitals from "eslint-config-next/core-web-vitals";
import nextTypescript from "eslint-config-next/typescript";

const config = [
  ...nextCoreWebVitals,
  ...nextTypescript,
  { ignores: [".next/**", "coverage/**", "playwright-report/**", "src/lib/api/schema.d.ts", "server-hooks/**"] },
  { rules: { "@typescript-eslint/no-unused-vars": ["warn", { argsIgnorePattern: "^_" }] } },
  {
    // Sin HTML sin escapar: los textos del modelo se renderizan siempre como texto (spec 04, RN-11)
    rules: {
      "no-restricted-syntax": [
        "error",
        {
          selector: "JSXAttribute[name.name='dangerouslySetInnerHTML']",
          message: "Prohibido: los textos del modelo y del usuario se renderizan como texto (RN-11).",
        },
      ],
    },
  },
];
export default config;
