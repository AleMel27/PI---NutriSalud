import { ChangeDetectionStrategy, Component } from '@angular/core';
import { AvatarComponent } from '../../shared/components/avatar/avatar.component';
import { IconComponent } from '../../shared/components/icon/icon.component';

@Component({
  selector: 'app-perfil-page',
  standalone: true,
  imports: [AvatarComponent, IconComponent],
  templateUrl: './perfil.page.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class PerfilPage {
  readonly profile = {
    name: 'Dra. Valeria Ruiz',
    initials: 'VR',
    role: 'Médica ocupacional',
    organization: 'NutriSalud',
    accountStatus: 'Activa',
  };
}
