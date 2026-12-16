import { Routes } from '@angular/router';

export const routes: Routes = [
  {
    path: '',
    loadComponent: () =>
      import('./features/home/home.component').then((m) => m.HomeComponent),
  },
  { path: 'abordagem', redirectTo: 'cadastro', pathMatch: 'full' },
  {
    path: 'studio',
    loadComponent: () =>
      import('./features/studio/studio.component').then((m) => m.StudioComponent),
  },
  {
    path: 'tool',
    loadComponent: () =>
      import('./features/tool/tool.component').then((m) => m.ToolComponent),
  },
  {
    path: 'modeloq',
    loadComponent: () =>
      import('./features/modeloq/modeloq.component').then((m) => m.ModeloqComponent),
  },
  {
    path: 'empresa',
    loadComponent: () =>
      import('./features/company/company.component').then((m) => m.CompanyComponent),
  },
  {
    path: 'legislacao',
    loadComponent: () =>
      import('./features/legislation/legislation.component').then((m) => m.LegislationComponent),
  },
  {
    path: 'contato',
    loadComponent: () =>
      import('./features/contact/contact.component').then((m) => m.ContactComponent),
  },
  {
    path: 'cadastro',
    loadComponent: () =>
      import('./features/billing/cadastro.component').then((m) => m.CadastroComponent),
  },
  {
    path: 'confirmar',
    loadComponent: () =>
      import('./features/account/confirm.component').then((m) => m.ConfirmComponent),
  },
  {
    path: 'senha',
    loadComponent: () =>
      import('./features/account/password.component').then((m) => m.PasswordComponent),
  },
  { path: 'pagamento', redirectTo: 'cadastro', pathMatch: 'full' },
  { path: '**', redirectTo: '' },
];
