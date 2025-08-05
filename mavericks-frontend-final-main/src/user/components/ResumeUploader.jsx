import React, { useState } from "react";

const ResumeUploader = () => {
  const [file, setFile] = useState(null);
  const [loading, setLoading] = useState(false);
  const [skills, setSkills] = useState([]); // changed from string to array
  const [error, setError] = useState("");
  const [assessment, setAssessment] = useState(null); // new state
  const [difficulty, setDifficulty] = useState("medium"); // new state
  
  // User information state
  const [userInfo, setUserInfo] = useState({
    name: "",
    email: "",
    age: "",
    gender: "",
    location: ""
  });

  const handleFileChange = (e) => {
    setFile(e.target.files[0]);
    setError("");
    setSkills([]);
    setAssessment(null);
  };

  const handleUpload = async () => {
    if (!file) {
      setError("Please select a file first.");
      return;
    }

    // Validate required user info
    if (!userInfo.name.trim() || !userInfo.email.trim()) {
      setError("Please provide both name and email to save your data.");
      return;
    }

    setLoading(true);
    setError("");
    setSkills([]);
    setAssessment(null);

    try {
      const formData = new FormData();
      formData.append("file", file);
      
      // Add user information to form data
      formData.append("name", userInfo.name.trim());
      formData.append("email", userInfo.email.trim());
      if (userInfo.age) formData.append("age", userInfo.age);
      if (userInfo.gender) formData.append("gender", userInfo.gender);
      if (userInfo.location) formData.append("location", userInfo.location.trim());

      const API_BASE =
        process.env.REACT_APP_API_BASE || "http://127.0.0.1:8002";
      const response = await fetch(`${API_BASE}/analyze_resume`, {
        method: "POST",
        body: formData,
      });

      if (!response.ok) {
        const errText = await response.text();
        throw new Error(`Server error (${response.status}): ${errText}`);
      }

      const data = await response.json();

      if (data.skills) {
        setSkills(data.skills); // now an array
        if (data.firebase_stored) {
          setError(""); // Clear any previous errors
          // You could add a success message here if desired
        }
      } else if (data.error) {
        setError(`Analysis failed: ${data.error}`);
      } else {
        setError("Unexpected response from server.");
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const handleGenerateAssessment = async () => {
    try {
      const API_BASE =
        process.env.REACT_APP_API_BASE || "http://127.0.0.1:8002";
      const response = await fetch(`${API_BASE}/generate_assessment`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          skills: skills,
          difficulty: difficulty,
        }),
      });

      if (!response.ok) {
        const errText = await response.text();
        throw new Error(`Server error (${response.status}): ${errText}`);
      }

      const data = await response.json();
      if (data.success) {
        setAssessment(data.assessment);
      } else {
        setError("Assessment generation failed.");
      }
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div className="resume-uploader">
      <h2>Upload Your Resume</h2>
      
      {/* User Information Form */}
      <div className="user-info-form" style={{ marginBottom: "1.5rem", padding: "1rem", border: "1px solid #ddd", borderRadius: "8px", backgroundColor: "#f9f9f9" }}>
        <h3 style={{ marginTop: "0", marginBottom: "1rem", color: "#333" }}>Your Information</h3>
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "1rem", marginBottom: "1rem" }}>
          <div>
            <label style={{ display: "block", marginBottom: "0.5rem", fontWeight: "bold" }}>Name *</label>
            <input
              type="text"
              value={userInfo.name}
              onChange={(e) => setUserInfo({...userInfo, name: e.target.value})}
              placeholder="Enter your full name"
              style={{ width: "100%", padding: "0.5rem", border: "1px solid #ccc", borderRadius: "4px" }}
              required
            />
          </div>
          <div>
            <label style={{ display: "block", marginBottom: "0.5rem", fontWeight: "bold" }}>Email *</label>
            <input
              type="email"
              value={userInfo.email}
              onChange={(e) => setUserInfo({...userInfo, email: e.target.value})}
              placeholder="Enter your email"
              style={{ width: "100%", padding: "0.5rem", border: "1px solid #ccc", borderRadius: "4px" }}
              required
            />
          </div>
        </div>
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: "1rem" }}>
          <div>
            <label style={{ display: "block", marginBottom: "0.5rem", fontWeight: "bold" }}>Age</label>
            <input
              type="number"
              value={userInfo.age}
              onChange={(e) => setUserInfo({...userInfo, age: e.target.value})}
              placeholder="Age"
              min="16"
              max="100"
              style={{ width: "100%", padding: "0.5rem", border: "1px solid #ccc", borderRadius: "4px" }}
            />
          </div>
          <div>
            <label style={{ display: "block", marginBottom: "0.5rem", fontWeight: "bold" }}>Gender</label>
            <select
              value={userInfo.gender}
              onChange={(e) => setUserInfo({...userInfo, gender: e.target.value})}
              style={{ width: "100%", padding: "0.5rem", border: "1px solid #ccc", borderRadius: "4px" }}
            >
              <option value="">Select gender</option>
              <option value="male">Male</option>
              <option value="female">Female</option>
              <option value="other">Other</option>
              <option value="prefer-not-to-say">Prefer not to say</option>
            </select>
          </div>
          <div>
            <label style={{ display: "block", marginBottom: "0.5rem", fontWeight: "bold" }}>Location</label>
            <input
              type="text"
              value={userInfo.location}
              onChange={(e) => setUserInfo({...userInfo, location: e.target.value})}
              placeholder="City, Country"
              style={{ width: "100%", padding: "0.5rem", border: "1px solid #ccc", borderRadius: "4px" }}
            />
          </div>
        </div>
        <p style={{ fontSize: "0.9rem", color: "#666", marginTop: "0.5rem", marginBottom: "0" }}>* Required fields</p>
      </div>
      
      {/* Resume Upload Section */}
      <div style={{ marginBottom: "1rem" }}>
        <label style={{ display: "block", marginBottom: "0.5rem", fontWeight: "bold" }}>Resume File</label>
        <input
          type="file"
          accept=".txt,.pdf,.doc,.docx"
          onChange={handleFileChange}
          style={{ marginBottom: "1rem" }}
        />
      </div>
      
      <button onClick={handleUpload} disabled={loading} style={{ padding: "0.75rem 1.5rem", fontSize: "1rem", fontWeight: "bold" }}>
        {loading ? "Analyzing..." : "Upload & Analyze"}
      </button>

      {error && <p style={{ color: "red" }}>{error}</p>}

      {skills.length > 0 && (
        <div style={{ marginTop: "1rem" }}>
          <h3>Extracted Skills</h3>
          <ul>
            {skills.map((skill, index) => (
              <li key={index}>{skill}</li>
            ))}
          </ul>

          <label>
            Difficulty:
            <select
              value={difficulty}
              onChange={(e) => setDifficulty(e.target.value)}
              style={{ marginLeft: "0.5rem" }}
            >
              <option value="easy">Easy</option>
              <option value="medium">Medium</option>
              <option value="hard">Hard</option>
            </select>
          </label>

          <button
            onClick={handleGenerateAssessment}
            style={{ marginTop: "1rem" }}
          >
            Generate Assessment
          </button>
        </div>
      )}

      {assessment && (
        <div style={{ marginTop: "2rem" }}>
          <h3>Generated Assessment</h3>
          <ul>
            {assessment.questions.map((q, index) => (
              <li key={q.id}>
                <strong>Q{index + 1}:</strong> {q.question}
                <br />
                <em>Options:</em> {q.options.join(", ")}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
};

export default ResumeUploader;
