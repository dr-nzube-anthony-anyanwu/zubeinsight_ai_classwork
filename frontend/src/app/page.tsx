import { redirect } from "next/navigation";

// The journey starts with your projects (the sign-in page if signed out).
export default function Home() {
  redirect("/projects");
}
