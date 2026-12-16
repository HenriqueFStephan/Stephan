/** Canonical NR-1 PDF. Chapter 1.5 citations on the legislation page point here. */
export const NR1_NORM_PDF_URL =
  'https://www.gov.br/trabalho-e-emprego/pt-br/acesso-a-informacao/participacao-social/conselhos-e-orgaos-colegiados/comissao-tripartite-partitaria-permanente/normas-regulamentadora/normas-regulamentadoras-vigentes/nr-01-atualizada-2025-i-3.pdf';

/** A cited item in nr-01-atualizada-2025-i-3.pdf. `top` is points from the top of that page. */
export interface Nr1Cite {
  label: string;
  page: number;
  top: number;
}

/**
 * Opens the official PDF on the cited item.
 * The file has no named destinations, so the link uses the page and the heading's position.
 */
export function nr1SectionUrl(cite: Pick<Nr1Cite, 'page' | 'top'>): string {
  const viewTop = Math.max(0, Math.round(cite.top - 48));
  return `${NR1_NORM_PDF_URL}#page=${cite.page}&zoom=140,50,${viewTop}`;
}