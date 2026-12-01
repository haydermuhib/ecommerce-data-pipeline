import crypto from 'node:crypto';
import { hashPassword } from '../src/auth.js';

const VALID_ROLES = new Set(['viewer', 'analyst', 'admin']);

const [, , username, role, password] = process.argv;
if (!username || !role || !password || !VALID_ROLES.has(role)) {
  console.error('Usage: node scripts/hash-password.mjs <username> <viewer|analyst|admin> <password>');
  process.exit(1);
}

const salt = crypto.randomBytes(16).toString('hex');
const iterations = 100000;
const hash = await hashPassword(password, salt, iterations);

console.log(JSON.stringify({ [username]: { role, salt, hash, iterations } }, null, 2));
