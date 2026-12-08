import { inject } from '@angular/core';
import { CanActivateChildFn, Router } from '@angular/router';
import { Role } from '../models/api.models';
import { AuthService } from '../services/auth.service';

export const authGuard: CanActivateChildFn = async (route) => {
  const auth = inject(AuthService);
  const router = inject(Router);
  const user = await auth.ensureProfile();
  if (!user) return router.createUrlTree(['/login']);
  const roles = route.data['roles'] as readonly Role[] | undefined;
  return !roles || roles.includes(user.rol) ? true : router.createUrlTree(['/perfil']);
};
