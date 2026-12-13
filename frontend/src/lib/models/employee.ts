export type Employee = {
  employee_id: string;
  first_name: string;
  last_name: string;
  pin?: string | null;
  created_at?: string;
  updated_at?: string;
};

export type EmployeeInput = {
  first_name: string;
  last_name: string;
};

export type EmployeeUpdate = {
  first_name: string;
  last_name: string;
};

export type PhotoCaptureJob = {
  status: "verifying" | "capturing" | "training" | "completed" | "failed";
  message?: string;
  photos_saved?: number;
  employee_created?: boolean;
  error?: string;
};

export type FaceScanJob = {
  status: "scanning" | "completed" | "failed";
  recognized?: boolean;
  employee_id?: string | null;
  employee?: Employee | null;
  similarity?: number;
  ambiguous?: boolean;
  margin?: number | null;
  threshold?: number;
  allowed?: boolean;
  error?: string;
};
