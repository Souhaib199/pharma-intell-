type AuthWordmarkProps = { className?: string };

export function AuthWordmark({ className = "" }: AuthWordmarkProps) {
  return <img className={`authWordmark ${className}`.trim()} src="/medixos-logo-light.png" alt="MedixOS" />;
}
