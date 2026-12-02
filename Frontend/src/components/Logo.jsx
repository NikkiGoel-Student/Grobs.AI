import { Link } from 'react-router-dom';
import { Zap } from 'lucide-react';

const Logo = ({ to }) => (
  <Link to={to} className="flex items-center gap-3 text-xl font-bold text-white">
    <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-600"><Zap size={20} className="fill-white" aria-hidden /></span>GROBS.AI
  </Link>
);
export default Logo;
