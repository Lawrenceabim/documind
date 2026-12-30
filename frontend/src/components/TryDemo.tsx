import { useNavigate } from "react-router";
import { useDemo } from "../api/queries";
import { Problem } from "./ui";

export function TryDemo() {
  const demo = useDemo();
  const navigate = useNavigate();
  return (
    <div className="try-demo">
      <button
        type="button"
        disabled={demo.isPending}
        onClick={() => demo.mutate(undefined, { onSuccess: () => navigate("/") })}
      >
        {demo.isPending ? "Opening the demo" : "Try the demo"}
      </button>
      <span>No account needed</span>
      <Problem error={demo.error} />
    </div>
  );
}
