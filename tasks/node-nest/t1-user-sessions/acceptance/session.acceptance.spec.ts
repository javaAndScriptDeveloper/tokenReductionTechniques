// Hidden acceptance test used by the benchmark grader.
import 'reflect-metadata';
import { RequestMethod } from '@nestjs/common';
import { METHOD_METADATA, PATH_METADATA } from '@nestjs/common/constants';
import { SessionService } from './session.service';
import { AuthController } from '../auth/auth.controller';

describe('sessions acceptance', () => {
  it('SessionService.findByUserId delegates to the repository', async () => {
    const sessions = [{ id: 1 }, { id: 2 }];
    const repo: any = { findByUserId: jest.fn().mockResolvedValue(sessions) };
    const service: any = new SessionService(repo);
    await expect(service.findByUserId({ userId: 7 })).resolves.toBe(sessions);
    expect(repo.findByUserId).toHaveBeenCalledWith({ userId: 7 });
  });

  it('AuthController exposes GET sessions and DELETE sessions/:id', () => {
    const proto: any = AuthController.prototype;
    const routes = Object.getOwnPropertyNames(proto)
      .map((name) => proto[name])
      .filter((fn) => typeof fn === 'function')
      .map((fn) => ({
        path: String(Reflect.getMetadata(PATH_METADATA, fn) ?? '').replace(/^\//, ''),
        method: Reflect.getMetadata(METHOD_METADATA, fn),
      }));
    expect(routes).toContainEqual({ path: 'sessions', method: RequestMethod.GET });
    expect(routes).toContainEqual({ path: 'sessions/:id', method: RequestMethod.DELETE });
  });
});
