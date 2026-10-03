import axe from "axe-core";

/** Violaciones axe de gravedad serious/critical (spec 04, CA-14). El contraste real se mide en
 * el navegador (e2e): jsdom no calcula estilos. */
export async function seriousViolations(container: Element): Promise<string[]> {
  const results = await axe.run(container, {
    rules: { "color-contrast": { enabled: false }, region: { enabled: false } },
  });
  return results.violations
    .filter((v) => v.impact === "serious" || v.impact === "critical")
    .map((v) => `${v.id}: ${v.help} (${v.nodes.map((n) => n.target.join(" ")).join(", ")})`);
}
