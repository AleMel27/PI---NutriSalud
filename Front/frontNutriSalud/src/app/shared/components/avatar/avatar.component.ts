import { ChangeDetectionStrategy, Component, input } from '@angular/core';
import { AvatarColor } from '../../../core/models/nutrisalud.models';

@Component({
  selector: 'app-avatar',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <span [class]="'avatar avatar-' + color() + (small() ? ' avatar-small' : '')">
      {{ initials() }}
    </span>
  `,
  styles: `
    :host {
      display: inline-flex;
      flex: 0 0 auto;
    }
  `,
})
export class AvatarComponent {
  readonly initials = input.required<string>();
  readonly color = input<AvatarColor>('blue');
  readonly small = input<boolean>(false);
}
