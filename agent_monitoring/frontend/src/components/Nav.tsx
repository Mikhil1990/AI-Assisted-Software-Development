import { NavLink } from "react-router-dom";

export default function Nav() {
  const linkClass = ({ isActive }: { isActive: boolean }) => `nav-link${isActive ? " active" : ""}`;
  return (
    <nav className="top-nav">
      <span className="brand">Agent Monitoring</span>
      <NavLink to="/" end className={linkClass}>
        Dashboard
      </NavLink>
      <NavLink to="/runs" className={linkClass}>
        Runs
      </NavLink>
      <NavLink to="/approvals" className={linkClass}>
        Approvals
      </NavLink>
    </nav>
  );
}
