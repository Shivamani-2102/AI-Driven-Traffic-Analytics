"use client";

import {
  createContext,
  useContext,
  useEffect,
  useState,
  ReactNode,
} from "react";

import api from "@/lib/api";


// ============================================================
// TYPES
// ============================================================

type Role =
  | "ADMIN"
  | "OPERATOR"
  | "ANALYST"
  | "VIEWER";

type User = {
  email: string;
  name: string;
  role: Role;
};

type AuthContextType = {
  user: User | null;
  loading: boolean;

  login: (
    email: string,
    password: string,
    remember: boolean
  ) => Promise<any>;

  logout: () => void;

  can: (permission: string) => boolean;
};


// ============================================================
// AUTH CONTEXT
// ============================================================

const AuthCtx =
  createContext<AuthContextType | null>(null);


// ============================================================
// AUTH PROVIDER
// ============================================================

export function AuthProvider({
  children,
}: {
  children: ReactNode;
}) {
  const [user, setUser] =
    useState<User | null>(null);

  const [loading, setLoading] =
    useState(true);


  // ==========================================================
  // RESTORE EXISTING LOGIN
  // ==========================================================

  useEffect(() => {
    const restoreSession = async () => {
      const token =
        localStorage.getItem("token");

      if (!token) {
        setUser(null);
        setLoading(false);
        return;
      }

      try {
        const response =
          await api.get("/api/auth/me");

        const data = response.data;

        setUser({
          email: data.email,
          name: data.name,
          role: data.role as Role,
        });
      } catch (error) {
        console.error(
          "Session restore failed:",
          error
        );

        localStorage.removeItem("token");
        localStorage.removeItem("refresh");

        setUser(null);
      } finally {
        setLoading(false);
      }
    };

    restoreSession();
  }, []);


  // ==========================================================
  // LOGIN
  // ==========================================================

  const login = async (
    email: string,
    password: string,
    remember: boolean
  ) => {
    try {
      const cleanEmail =
        email.trim();

      if (!cleanEmail) {
        throw new Error(
          "Email is required."
        );
      }

      if (!password) {
        throw new Error(
          "Password is required."
        );
      }

      console.log(
        "========== LOGIN =========="
      );

      console.log(
        "Email:",
        cleanEmail
      );

      console.log(
        "Remember:",
        remember
      );


      // ------------------------------------------------------
      // IMPORTANT
      //
      // FastAPI OAuth2PasswordRequestForm expects:
      //
      // Content-Type:
      // application/x-www-form-urlencoded
      //
      // Fields:
      // username
      // password
      // ------------------------------------------------------

      const formData =
        new URLSearchParams();

      formData.set(
        "username",
        cleanEmail
      );

      formData.set(
        "password",
        password
      );


      // ------------------------------------------------------
      // LOGIN REQUEST
      // ------------------------------------------------------

      const response =
        await api.post(
          `/api/auth/login?remember=${remember}`,
          formData.toString(),
          {
            headers: {
              "Content-Type":
                "application/x-www-form-urlencoded",
            },
          }
        );


      // ------------------------------------------------------
      // RESPONSE
      // ------------------------------------------------------

      const data =
        response.data;

      console.log(
        "LOGIN SUCCESS:",
        data
      );


      // ------------------------------------------------------
      // VALIDATE ACCESS TOKEN
      // ------------------------------------------------------

      if (!data?.access_token) {
        throw new Error(
          "Backend did not return an access token."
        );
      }


      // ------------------------------------------------------
      // SAVE ACCESS TOKEN
      // ------------------------------------------------------

      localStorage.setItem(
        "token",
        data.access_token
      );


      // ------------------------------------------------------
      // SAVE REFRESH TOKEN
      // ------------------------------------------------------

      if (data.refresh_token) {
        localStorage.setItem(
          "refresh",
          data.refresh_token
        );
      } else {
        localStorage.removeItem(
          "refresh"
        );
      }


      // ------------------------------------------------------
      // CREATE USER SESSION
      // ------------------------------------------------------

      const loggedInUser: User = {
        email: cleanEmail,

        name:
          data.name ||
          cleanEmail.split("@")[0],

        role:
          (data.role as Role) ||
          "VIEWER",
      };

      setUser(
        loggedInUser
      );


      // ------------------------------------------------------
      // OPTIONAL PASSWORD CHANGE FLAG
      // ------------------------------------------------------

      if (
        data.must_change_password !==
        undefined
      ) {
        localStorage.setItem(
          "must_change_password",
          String(
            data.must_change_password
          )
        );
      }


      return data;

    } catch (error: any) {

      console.error(
        "========== LOGIN ERROR =========="
      );

      console.error(
        "HTTP STATUS:",
        error?.response?.status
      );

      console.error(
        "SERVER RESPONSE:",
        error?.response?.data
      );

      console.error(
        "ERROR MESSAGE:",
        error?.message
      );


      // ------------------------------------------------------
      // PROVIDE A CLEAN ERROR MESSAGE
      // ------------------------------------------------------

      const detail =
        error?.response?.data?.detail;

      if (Array.isArray(detail)) {
        const message = detail
          .map(
            (item: any) =>
              item?.msg ||
              JSON.stringify(item)
          )
          .join(", ");

        throw new Error(
          message ||
            "Login request validation failed."
        );
      }

      if (
        typeof detail === "string"
      ) {
        throw new Error(detail);
      }

      throw new Error(
        error?.message ||
          "Unable to login."
      );
    }
  };


  // ==========================================================
  // LOGOUT
  // ==========================================================

  const logout = () => {
    localStorage.removeItem(
      "token"
    );

    localStorage.removeItem(
      "refresh"
    );

    localStorage.removeItem(
      "must_change_password"
    );

    setUser(null);
  };


  // ==========================================================
  // ROLE / PERMISSION CHECK
  // ==========================================================

  const can = (
    permission: string
  ): boolean => {
    if (!user) {
      return false;
    }

    const permissions:
      Record<string, Role[]> = {

      manageUsers: [
        "ADMIN",
      ],

      manageCameras: [
        "ADMIN",
        "OPERATOR",
      ],

      reports: [
        "ADMIN",
        "ANALYST",
      ],

      experiments: [
        "ADMIN",
        "ANALYST",
      ],

      acknowledge: [
        "ADMIN",
        "OPERATOR",
      ],
    };

    const allowedRoles =
      permissions[permission];

    if (!allowedRoles) {
      return false;
    }

    return allowedRoles.includes(
      user.role
    );
  };


  // ==========================================================
  // CONTEXT
  // ==========================================================

  return (
    <AuthCtx.Provider
      value={{
        user,
        loading,
        login,
        logout,
        can,
      }}
    >
      {children}
    </AuthCtx.Provider>
  );
}


// ============================================================
// USE AUTH HOOK
// ============================================================

export function useAuth() {
  const context =
    useContext(AuthCtx);

  if (!context) {
    throw new Error(
      "useAuth must be used inside AuthProvider."
    );
  }

  return context;
}