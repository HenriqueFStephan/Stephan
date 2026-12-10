/** Anexo B on /modeloq. Closed options only: no name, email, or free text. */

export interface SocioOption {
  id: string;
  label: string;
}

export interface SocioField {
  id: string;
  n: number;
  label: string;
  kind: 'number' | 'choice' | 'state';
  unit?: string;
  min?: number;
  max?: number;
  options?: readonly SocioOption[];
}

export const BRAZIL_STATES: readonly SocioOption[] = [
  { id: 'AC', label: 'Acre' },
  { id: 'AL', label: 'Alagoas' },
  { id: 'AP', label: 'Amapá' },
  { id: 'AM', label: 'Amazonas' },
  { id: 'BA', label: 'Bahia' },
  { id: 'CE', label: 'Ceará' },
  { id: 'DF', label: 'Distrito Federal' },
  { id: 'ES', label: 'Espírito Santo' },
  { id: 'GO', label: 'Goiás' },
  { id: 'MA', label: 'Maranhão' },
  { id: 'MT', label: 'Mato Grosso' },
  { id: 'MS', label: 'Mato Grosso do Sul' },
  { id: 'MG', label: 'Minas Gerais' },
  { id: 'PA', label: 'Pará' },
  { id: 'PB', label: 'Paraíba' },
  { id: 'PR', label: 'Paraná' },
  { id: 'PE', label: 'Pernambuco' },
  { id: 'PI', label: 'Piauí' },
  { id: 'RJ', label: 'Rio de Janeiro' },
  { id: 'RN', label: 'Rio Grande do Norte' },
  { id: 'RS', label: 'Rio Grande do Sul' },
  { id: 'RO', label: 'Rondônia' },
  { id: 'RR', label: 'Roraima' },
  { id: 'SC', label: 'Santa Catarina' },
  { id: 'SP', label: 'São Paulo' },
  { id: 'SE', label: 'Sergipe' },
  { id: 'TO', label: 'Tocantins' },
];

export const SOCIO_FIELDS: readonly SocioField[] = [
  {
    id: 'age_years',
    n: 1,
    label: 'Idade (em anos completos)',
    kind: 'number',
    unit: 'anos',
    min: 14,
    max: 120,
  },
  {
    id: 'gender',
    n: 2,
    label: 'Gênero',
    kind: 'choice',
    options: [
      { id: 'male', label: 'Masculino' },
      { id: 'female', label: 'Feminino' },
      { id: 'other', label: 'Outro' },
      { id: 'undisclosed', label: 'Prefiro não responder' },
    ],
  },
  {
    id: 'state',
    n: 3,
    label: 'Estado de residência atual no Brasil',
    kind: 'state',
  },
  {
    id: 'education_years',
    n: 4,
    label: 'Escolaridade máxima concluída (em anos completos)',
    kind: 'number',
    unit: 'anos',
    min: 0,
    max: 40,
  },
  {
    id: 'sector',
    n: 5,
    label: 'Setor de atuação econômica do emprego atual',
    kind: 'choice',
    options: [
      { id: 'industry', label: 'Indústria' },
      { id: 'commerce', label: 'Comércio' },
      { id: 'health', label: 'Saúde' },
      { id: 'education', label: 'Educação' },
      { id: 'technology', label: 'Tecnologia' },
      { id: 'finance', label: 'Finanças' },
      { id: 'services', label: 'Serviços' },
      { id: 'other', label: 'Outro' },
    ],
  },
  {
    id: 'tenure_months',
    n: 6,
    label: 'Tempo de atuação na empresa atual (em meses completos)',
    kind: 'number',
    unit: 'meses',
    min: 0,
    max: 720,
  },
  {
    id: 'contract',
    n: 7,
    label: 'Regime de contratação',
    kind: 'choice',
    options: [
      { id: 'clt', label: 'CLT' },
      { id: 'public_statute', label: 'Estatutário/Servidor Público' },
      { id: 'pj', label: 'PJ/Autônomo' },
      { id: 'informal', label: 'Informal' },
    ],
  },
  {
    id: 'remote',
    n: 8,
    label: 'Trabalho em modelo remoto/home office',
    kind: 'choice',
    options: [
      { id: 'remote', label: 'Sim, totalmente' },
      { id: 'onsite', label: 'Não, totalmente presencial' },
      { id: 'hybrid', label: 'Modelo híbrido' },
    ],
  },
];
