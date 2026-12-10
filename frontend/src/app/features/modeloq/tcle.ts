/**
 * Consent term for the UNICAMP revalidation page (/modeloq).
 * Wording follows the term supplied for this study, including where a sentence
 * is inconsistent or still reads as drafted. The page and the downloaded file
 * are built from this list so they stay the same text.
 */

export interface TcleRun {
  text: string;
  href?: string;
}

export interface TcleBlock {
  kind: 'h1' | 'meta' | 'h2' | 'p' | 'sign' | 'save' | 'choice';
  runs?: TcleRun[];
}

function run(text: string, href?: string): TcleRun {
  return href ? { text, href } : { text };
}

function block(kind: TcleBlock['kind'], ...parts: Array<string | TcleRun>): TcleBlock {
  return { kind, runs: parts.map((part) => (typeof part === 'string' ? run(part) : part)) };
}

export const TCLE_BLOCKS: readonly TcleBlock[] = [
  block('h1', 'TERMO DE CONSENTIMENTO LIVRE E ESCLARECIDO (TCLE)'),
  block(
    'meta',
    'Título do projeto: Revalidação do Health and Safety Executive — Indicator Tool (HSE-IT) em trabalhadores do mercado de trabalho brasileiro',
  ),
  block('meta', 'Número do CAAE: 03550126.0.0000.5404'),
  block('meta', 'Equipe de pesquisadores: Celso Stephan e Renata Cristina Sobral Stephan'),

  block('h2', 'APRESENTAÇÃO DA PESQUISA'),
  block(
    'p',
    'Você está sendo convidado a participar da pesquisa Revalidação do Health and Safety Executive — Indicator Tool (HSE-IT) em trabalhadores do mercado de trabalho brasileiro, que será realizada na UNICAMP – Universidade Estadual de Campinas sob responsabilidade do pesquisador Celso Stephan, que forneceu as informações presentes neste documento.',
  ),
  block(
    'p',
    'Este documento, chamado Termo de Consentimento Livre e Esclarecido (TCLE), visa assegurar seus direitos como participante e será disponibilizado por meio eletrônico no seu acesso ao site ',
    run('www.stephan.net.br', 'https://www.stephan.net.br'),
    ' por meio de link de convite. Este termo pode ser baixado nesse link e deve ser salvo em local seguro e de fácil acesso para uso futuro, ou impresso e guardado.',
  ),
  block(
    'p',
    'Por favor, leia com atenção e calma, buscando entender completamente a proposta da pesquisa. Se tiver dúvidas sobre qualquer ponto da pesquisa ou de sua participação, antes ou mesmo depois de concordar em ser participante da pesquisa, você poderá esclarecê-las com o pesquisador da equipe pelos meios de contato descritos neste Termo. Se preferir, você pode consultar seus familiares e/ou outras pessoas antes de decidir participar. Não haverá qualquer tipo de penalização ou prejuízo se você não quiser participar.',
  ),

  block('h2', 'INFORMAÇÕES SOBRE ESTA PESQUISA'),
  block(
    'p',
    'Objetivos: O objetivo desta pesquisa será testar a consistência interna de um questionário de avaliação de fatores psicossociais de risco na organização do trabalho.',
  ),
  block(
    'p',
    'Importância do estudo: O referido questionário é um dos instrumentos utilizados na avaliação de fatores de riscos à saúde mental de trabalhadores na organização do trabalho e ajuda na caracterização e identificação desses riscos, com o objetivo de controlá-los.',
  ),
  block(
    'p',
    'Procedimentos e metodologias: Sua participação no estudo consistirá em responder um questionário de 35 perguntas relativas a situações no seu ambiente de trabalho. As respostas a essas perguntas serão categorizadas em 5 opções (algumas perguntas entre o “NUNCA” e o “SEMPRE”, outras entre “DISCORDO TOTALMENTE” a “CONCORDO TOTALMENTE”). Você não deve participar deste estudo se você não exerce atividade profissional.',
  ),
  block(
    'p',
    'Os dados obtidos durante esta pesquisa serão armazenados pelo período de 5 anos em servidor no Brasil, com acesso restrito ao pesquisador responsável. Não serão armazenados nenhum dado que possam o identificar.',
  ),
  block(
    'p',
    'Tratamento dos dados: Esta pesquisa prevê o armazenamento dos dados coletados em repositório de dados, em local virtual de acesso público, com o objetivo de possível reutilização, verificação e compartilhamento em trabalhos de colaboração científica com outros grupos de pesquisa.',
  ),
  block(
    'p',
    'Sua identidade não será revelada nesses dados, pois os dados só serão armazenados de forma anônima (isto é, os dados não terão identificação), utilizando mecanismos que impedem a possibilidade de associação, direta ou indireta com você. Cabe ressaltar que quem compartilhar os dados também não terá possibilidade de identificação dos participantes de quem os dados se originaram. Sendo assim, não haverá possibilidade de reversão da anonimização.',
  ),
  block(
    'p',
    'Desconfortos e riscos previstos: Esta pesquisa apresenta riscos mínimos. Responder às questões pode provocar cansaço mental ou, eventualmente, reflexões sobre situações desconfortáveis vividas no trabalho. Para mitigar esses riscos, você pode pular perguntas ou interromper sua participação a qualquer momento, sem qualquer prejuízo. Este instrumento não constitui avaliação clínica ou diagnóstico. Caso sinta qualquer desconforto decorrente de sua participação, você poderá contatar diretamente os pesquisadores responsáveis para acolhimento, ou buscar o apoio gratuito do CVV (Centro de Valorização da Vida) pelo telefone 24h ',
    run('188', 'tel:188'),
    '.',
  ),
  block(
    'p',
    'Benefícios: Não há benefício direto garantido. Sua participação contribuirá para a melhoria de um instrumento científico usado na prevenção de adoecimento relacionado ao trabalho no Brasil.',
  ),
  block(
    'p',
    'Acompanhamento e assistência: Ficam os contatos abaixo disponíveis para quaisquer dúvidas ou esclarecimentos sobre a pesquisa.',
  ),
  block(
    'p',
    'Forma de contato com os pesquisadores: Em caso de dúvidas sobre a pesquisa, você poderá entrar em contato com o pesquisador Celso Stephan, ',
    run('(19) 99675-8905', 'tel:+5519996758905'),
    ', ',
    run('cstephan@unicamp.br', 'mailto:cstephan@unicamp.br'),
    '.',
  ),
  block(
    'p',
    'Forma de contato com Comitê de Ética em Pesquisa (CEP): O papel do CEP é avaliar e acompanhar os aspectos éticos de pesquisas envolvendo seres humanos, protegendo o(a)s participantes em seus direitos e dignidade. Em caso de dúvidas, denúncias ou reclamações sobre aspectos éticos de sua participação e sobre seus direitos como participante da pesquisa, entre em contato com a secretaria do Comitê de Ética em Pesquisa da UNICAMP (CEP-UNICAMP), de segunda a sexta-feira, das 08:00hs às 11:30hs e das 13:00hs às 17:30hs à Rua Saturnino de Brito, nº 45, Prédio do CCUEC, Piso 2, Ala BD3, Cidade Universitária, Campinas-SP. CEP: 13083-889; telefones ',
    run('(19) 3521-8936', 'tel:+551935218936'),
    ' e ',
    run('(19) 3521-7187', 'tel:+551935217187'),
    '; e-mail: ',
    run('cep@unicamp.br', 'mailto:cep@unicamp.br'),
    '. Se houver necessidade da intermediação da comunicação em Libras, você pode fazer contato com a Central TILS da Unicamp no site ',
    run('https://www.prg.unicamp.br/tils/', 'https://www.prg.unicamp.br/tils/'),
    ' e solicitar ajuda para comunicação com o CEP.',
  ),

  block('h2', 'GARANTIAS AOS PARTICIPANTES'),
  block(
    'p',
    'Esclarecimentos: Você será informado(a) e esclarecido(a) sobre os aspectos relevantes da pesquisa, antes, durante e depois da pesquisa, mesmo se esta informação causar sua recusa na participação ou sua saída da pesquisa.',
  ),
  block(
    'p',
    'Direito de recusa a participar e direito de retirada do consentimento: Você tem direito de se recusar a participar da pesquisa. É importante ressaltar, entretanto que, após enviado o questionário preenchido em sua totalidade, não será mais possível reverter sua participação, pois os dados serão anonimizados antes de serem armazenados e, dessa forma, não teremos informações que possam identificar e localizar sua resposta para excluí-la.',
  ),
  block(
    'p',
    'Sigilo e privacidade: Você tem garantia que sua identidade será mantida em sigilo, pois não serão pedidos nem salvos no banco de dados quaisquer informações que possam identificá-lo. A divulgação dos resultados será feita apenas de forma agregada, sem nenhum dado individualizado.',
  ),
  block(
    'p',
    'Ressarcimento: Não há previsão de ressarcimento de despesas causadas pela sua participação na pesquisa. Você será ressarcido(a) de todas as despesas causadas pela sua participação nesta pesquisa.',
  ),
  block(
    'p',
    'Assistência, indenização e medidas de reparação: Você tem direito de buscar indenização e reparação de danos se sentir prejudicado(a) pela participação nesta pesquisa, mesmo se já tiver concordado em participar da pesquisa e assinado TCLE.',
  ),
  block(
    'p',
    'Você receberá assistência integral e imediata, de forma gratuita, pelo tempo que for necessário, em caso de danos decorrentes da participação nesta pesquisa.',
  ),
  block('p', 'Entrega do TCLE: Você poderá salvar este Termo clicando no link “SALVAR” abaixo.'),
  { kind: 'save' },

  block('h2', 'CONSENTIMENTO LIVRE E ESCLARECIDO'),
  block(
    'p',
    'Após ter recebido esclarecimentos sobre a natureza da pesquisa, seus objetivos, métodos, benefícios previstos, potenciais riscos e desconfortos que esta pode acarretar, aceito ou não participar selecionando uma das opções abaixo:',
  ),
  { kind: 'choice' },

  block('h2', 'Responsabilidade do(a) Pesquisador(a)'),
  block(
    'p',
    'Asseguro ter cumprido as exigências da Resolução CNS/MS 466/2012, CNS/MS 510/2016 e complementares na elaboração do protocolo desta pesquisa e na obtenção deste Termo de Consentimento Livre e Esclarecido. Asseguro, também, ter lido, explicado e fornecido este documento ao participante da pesquisa. Informo que este estudo foi aprovado pelo CEP perante o qual o projeto foi apresentado. Comprometo-me a utilizar o material e os dados obtidos nesta pesquisa exclusivamente para as finalidades previstas neste documento ou conforme o consentimento dado pelo(a) participante.',
  ),
  block('sign', 'Celso Stephan.'),
];

export function tclePlainText(): string {
  const lines: string[] = [];
  for (const item of TCLE_BLOCKS) {
    if (item.kind === 'save') {
      lines.push('SALVAR');
      continue;
    }
    if (item.kind === 'choice') {
      lines.push('( ) Concordo em participar desta pesquisa');
      lines.push('( ) Não concordo em participar da pesquisa');
      continue;
    }
    lines.push((item.runs || []).map((piece) => piece.text).join(''));
  }
  return `${lines.join('\n\n')}\n`;
}
